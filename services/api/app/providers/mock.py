import re
import json
from typing import Any

from .base import AIProvider


def extract(label: str, prompt: str, fallback: str = "暂未设置") -> str:
    match = re.search(rf"^{re.escape(label)}：(.+)$", prompt, re.MULTILINE)
    return match.group(1).strip() if match else fallback


class MockProvider(AIProvider):
    async def generate_response(self, system_prompt: str, user_message: str, max_output_tokens: int = 800, safety_identifier: str | None = None) -> str:
        nickname = extract("称呼", system_prompt, "同学")
        grade = extract("年级", system_prompt)
        weak = extract("薄弱科目", system_prompt)
        target = extract("目标大学", system_prompt)
        minutes = extract("每日可学习时间", system_prompt, "90 分钟").replace(" 分钟 分钟", " 分钟")
        gap_match = re.search(r"各科目标差距：\n([^：\n]+)：当前 ([^%\n]+)%，目标 ([^%\n]+)%，差距 ([^\n]+)", system_prompt)
        task_match = re.search(r"今日任务：\n([^：\n]+)：([^（\n]+)（(\d+)分钟", system_prompt)
        if any(word in user_message for word in ("先学", "安排", "计划", "今天")):
            focus = gap_match.group(1) if gap_match else weak if weak != "暂未设置" else "最近最没有把握的科目"
            evidence = f"你最近三次加权后的{focus}得分率约为 {gap_match.group(2)}%，目标是 {gap_match.group(3)}%，目前差距 {gap_match.group(4)}。" if gap_match else f"档案中记录的薄弱科目是{focus}。"
            first_task = f"你今天已经有一项“{task_match.group(2)}”，预计 {task_match.group(3)} 分钟，先把它完成。" if task_match else "今天还没有生成任务，可以先完成一次错题复盘。"
            return (
                f"{nickname}，今天建议先从{focus}开始。{evidence}{first_task}\n\n"
                f"可以这样安排你今天的 {minutes}：\n"
                f"1. 先用 10 分钟回顾{focus}最近的错题，标出真正卡住的知识点。\n"
                f"2. 用 35 分钟只攻一个知识点：先看例题，再独立完成 2—3 题。\n"
                f"3. 休息 5 分钟，然后用 25 分钟复盘其他科目的当天内容。\n"
                f"4. 最后 10 分钟整理明天要解决的问题。\n\n"
                f"你的目标是{target}。今天不求做很多，先把第一件事做扎实。要不要告诉我，{focus}最近具体卡在哪一章？"
            )
        if "目标" in user_message or "大学" in user_message:
            return f"{nickname}，你的目标是{target}。我们会把它拆成成绩、排名和每日行动三个层次。现在最值得先确认的是：你离目标分数大约还有多少分，以及{weak}能贡献多少提升空间。"
        memory_match = re.search(r"相关长期记忆：\n- ([^\n]+)", system_prompt)
        remembered = f"我还记得：{memory_match.group(1)}。" if memory_match else ""
        return f"我在，{nickname}。{remembered}我会结合你目前的{grade}阶段、薄弱科目（{weak}）和目标（{target}）来回答。你可以再告诉我具体科目、章节或一道题，我会陪你把问题一步一步拆开。"

    async def generate_json(
        self,
        system_prompt: str,
        user_message: str,
        schema_name: str,
        schema: dict[str, Any],
        max_output_tokens: int = 600,
        safety_identifier: str | None = None,
    ) -> dict[str, Any]:
        payload = json.loads(user_message)
        messages = payload.get("messages", [])
        user_lines = [item.get("content", "")[:120] for item in messages if item.get("role") == "user"]
        old_summary = payload.get("existing_summary", "").strip()
        new_part = "；".join(line for line in user_lines if line)
        summary = "；".join(part for part in (old_summary, new_part) if part)[-1000:]
        return {"summary": summary or "暂无可沉淀的学习信息。", "memories": []}
