from collections import defaultdict
from datetime import date, timedelta

from .repositories import Repository
from .schemas import LearningDashboard, StudyTask, SubjectGap, WeeklyReview


WEIGHTS = (0.5, 0.3, 0.2)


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
                tasks.append({"title": f"{gap.subject}差距训练", "subject": gap.subject, "content": "回顾近期错题，完成一个薄弱知识点的针对性训练并记录结果。", "scheduled_date": scheduled, "estimated_minutes": minutes, "source_reason": f"目标得分率 {gap.target_rate}%，当前约 {gap.current_rate}%，差距 {gap.gap} 个百分点"})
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
