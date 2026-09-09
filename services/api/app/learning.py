from collections import defaultdict
from datetime import date, timedelta

from .repositories import Repository
from .schemas import LearningDashboard, StudyTask, SubjectGap, WeeklyReview


WEIGHTS = (0.5, 0.3, 0.2)

KNOWLEDGE_POINT_ROTATION = {
    "语文": ("论述类文本主旨", "文言文实词与翻译", "古诗词鉴赏", "语言文字运用", "作文审题与立意", "文学类文本作用题", "名篇名句默写"),
    "数学": ("函数性质与图像", "导数与单调性", "数列通项与求和", "立体几何", "概率与统计", "解析几何", "三角函数"),
    "英语": ("阅读理解主旨题", "完形填空上下文", "语法填空", "应用文写作", "读后续写", "阅读理解推断题", "词汇与长难句"),
    "物理": ("运动学图像", "牛顿运动定律", "能量与动量", "电场与电路", "磁场与带电粒子", "实验数据处理", "选修综合"),
    "化学": ("化学反应原理", "元素化合物", "有机化学基础", "化学实验", "物质结构与性质", "工艺流程题", "平衡与速率"),
    "生物": ("细胞代谢", "遗传规律", "稳态与调节", "生态系统", "生物技术实践", "实验设计", "伴性遗传"),
    "历史": ("时空定位", "材料主旨归纳", "因果关系分析", "史料实证", "中外历史纲要", "阶段特征", "开放性论述"),
    "政治": ("经济与社会", "政治与法治", "哲学原理", "文化传承", "逻辑与思维", "材料信息提取", "主观题组织"),
    "地理": ("自然地理过程", "人文区位因素", "区域认知", "地图与等值线", "地球运动", "综合题表达", "资源环境问题"),
}

DEFAULT_KNOWLEDGE_POINTS = ("近期错题归因", "核心概念辨析", "典型例题迁移", "限时基础训练", "易错点复查", "综合应用训练", "本周错题复盘")


def suggested_knowledge_point(subject: str, day_index: int) -> str:
    candidates = KNOWLEDGE_POINT_ROTATION.get(subject, DEFAULT_KNOWLEDGE_POINTS)
    return candidates[day_index % len(candidates)]


def calculate_gaps(exams, goal) -> list[SubjectGap]:
    if not goal:
        return []
    rates: dict[str, list[float]] = defaultdict(list)
    for exam in exams[:3]:
        for item in exam.subjects:
            rates[item.subject].append(round(item.score / item.full_score * 100, 2))
    gaps: list[SubjectGap] = []
    for target in goal.subject_targets:
        recent = rates.get(target.subject, [])
        current = None
        if recent:
            active_weights = WEIGHTS[: len(recent)]
            current = round(sum(value * weight for value, weight in zip(recent, active_weights)) / sum(active_weights), 2)
        target_rate = round(target.target_score / target.full_score * 100, 2)
        gap = round(target_rate - current, 2) if current is not None else None
        priority = "待录入" if gap is None else "高" if gap >= 10 else "中" if gap >= 5 else "低"
        gaps.append(SubjectGap(subject=target.subject, current_rate=current, target_rate=target_rate, gap=gap, priority=priority, recent_rates=recent))
    return sorted(gaps, key=lambda item: item.gap if item.gap is not None else -999, reverse=True)


def calculate_metrics(tasks: list[StudyTask], gaps: list[SubjectGap], today: date):
    due = [task for task in tasks if task.scheduled_date <= today and task.status != "cancelled"]
    completed = [task for task in due if task.status == "completed"]
    completion = round(len(completed) / len(due) * 100, 1) if due else 0.0
    known = [gap for gap in gaps if gap.current_rate is not None and gap.target_rate > 0]
    closeness = round(sum(min((gap.current_rate or 0) / gap.target_rate, 1) for gap in known) / len(known) * 100, 1) if known else 0.0
    completed_dates = {task.scheduled_date for task in completed}
    streak = 0
    cursor = today
    while cursor in completed_dates:
        streak += 1; cursor -= timedelta(days=1)
    continuity = round(min(streak / 7, 1) * 100, 1)
    index = round(closeness * 0.5 + completion * 0.3 + continuity * 0.2, 1)
    minutes = sum(task.actual_minutes or task.estimated_minutes for task in completed)
    return completion, closeness, continuity, index, minutes


class LearningService:
    def __init__(self, repository: Repository):
        self.repository = repository

    async def dashboard(self, user_id: str, today: date | None = None) -> LearningDashboard:
        today = today or date.today()
        exams = await self.repository.list_exams(user_id, limit=3)
        goal = await self.repository.get_goal(user_id)
        gaps = calculate_gaps(exams, goal)
        week_start = today - timedelta(days=today.weekday())
        tasks = await self.repository.list_tasks(user_id, week_start, week_start + timedelta(days=6))
        completion, closeness, continuity, index, minutes = calculate_metrics(tasks, gaps, today)
        return LearningDashboard(goal=goal, recent_exams=exams, gaps=gaps, today_tasks=[task for task in tasks if task.scheduled_date == today], weekly_tasks=tasks, task_completion_rate=completion, score_closeness=closeness, continuity=continuity, goal_achievement_index=index, total_study_minutes=minutes)

    async def generate_plan(self, user_id: str, start: date | None = None) -> list[StudyTask]:
        start = start or date.today()
        profile = await self.repository.get_profile(user_id)
        if not profile:
            raise LookupError("请先建立学生档案")
        dashboard = await self.dashboard(user_id, start)
        if not dashboard.goal:
            raise LookupError("请先设置目标成绩")
        known = [gap for gap in dashboard.gaps if gap.gap is not None]
        if not known:
            raise LookupError("请先录入至少一次包含目标学科的考试")
        daily_minutes = max(profile.daily_study_minutes or 90, 45)
        selected = known[:3]
        weights = [max(item.gap or 0, 3) for item in selected]
        total_weight = sum(weights)
        allocations = [max(15, round(daily_minutes * weight / total_weight / 5) * 5) for weight in weights]
        difference = daily_minutes - sum(allocations)
        allocations[0] = max(15, allocations[0] + difference)
        tasks = []
        for day_index in range(7):
            scheduled = start + timedelta(days=day_index)
            for gap, minutes in zip(selected, allocations):
                knowledge_point = suggested_knowledge_point(gap.subject, day_index)
                tasks.append({
                    "title": f"{gap.subject} · {knowledge_point}",
                    "subject": gap.subject,
                    "knowledge_point": knowledge_point,
                    "content": f"围绕“{knowledge_point}”回看一道近期错题并写出错误原因，再完成2—3道同类题，最后记录仍未解决的问题。",
                    "scheduled_date": scheduled,
                    "estimated_minutes": minutes,
                    "source_reason": f"目标得分率 {gap.target_rate}%，当前约 {gap.current_rate}%，差距 {gap.gap} 个百分点；知识点为系统轮换建议，可按实际错题调整",
                })
        return await self.repository.replace_plan(user_id, start, start + timedelta(days=6), tasks)

    async def create_review(self, user_id: str, today: date | None = None) -> WeeklyReview:
        today = today or date.today()
        dashboard = await self.dashboard(user_id, today)
        week_start = today - timedelta(days=today.weekday())
        largest = dashboard.gaps[0] if dashboard.gaps else None
        summary = f"本周任务完成率 {dashboard.task_completion_rate}%，累计有效学习 {dashboard.total_study_minutes} 分钟。"
        if largest and largest.gap is not None:
            summary += f" 当前最大差距是{largest.subject}（{largest.gap}个百分点），下周继续优先安排。"
        return await self.repository.save_review(user_id, week_start, dashboard, summary)
