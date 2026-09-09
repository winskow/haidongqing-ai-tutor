import json
import logging
import re
from collections.abc import Sequence

from pydantic import ValidationError

from .providers import AIProvider
from .providers.base import build_safety_identifier
from .repositories import Repository
from .schemas import MemoryCandidate, Message, StudentMemory

logger = logging.getLogger(__name__)

MEMORY_BATCH_SIZE = 12
MEMORY_BATCH_LIMIT = 20
MEMORY_RETRIEVAL_LIMIT = 5
SUBJECTS = ("语文", "数学", "英语", "物理", "化学", "生物", "历史", "地理", "政治", "信息技术")

MEMORY_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
        "memories": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "memory_type": {
                        "type": "string",
                        "enum": [
                            "learning_preference", "learning_difficulty", "study_habit",
                            "motivation", "commitment", "other",
                        ],
                    },
                    "subject": {"type": ["string", "null"]},
                    "content": {"type": "string"},
                    "importance": {"type": "integer"},
                    "confidence": {"type": "number"},
                },
                "required": ["memory_type", "subject", "content", "importance", "confidence"],
            },
        },
    },
    "required": ["summary", "memories"],
}

MEMORY_SYSTEM_PROMPT = """你负责维护高中生 AI Tutor 的外部学习记忆。
只提取未来辅导确实有用、由学生明确表达或对话直接支持的信息。
允许：讲解偏好、稳定学习困难、学习习惯、目标动机、明确承诺。
禁止：臆测人格、心理疾病、家庭经济、身份联系方式；不要把一次情绪贴成长期标签。
用客观中性表述，例如“最近两次数学任务延期”，不要写“学生懒惰”。
summary 是在 existing_summary 基础上的增量滚动摘要，保留仍然有效的信息，控制在 500 个汉字以内。
memories 只返回本批次新增或值得更新的长期信息；没有就返回空数组。"""


def _subject(text: str) -> str | None:
    return next((subject for subject in SUBJECTS if subject in text), None)


def extract_explicit_memory(text: str) -> MemoryCandidate | None:
    """Capture high-signal first-person facts without spending a model call."""
    compact = re.sub(r"\s+", " ", text).strip()
    if not 2 <= len(compact) <= 300:
        return None
    explicit = "记住" in compact
    preference = re.search(r"我.{0,24}(?:更|比较)?(?:喜欢|偏好)|我.{0,24}不喜欢|以后(?:讲题|解释|辅导)", compact)
    difficulty = re.search(r"我(?:总是|经常|容易).{0,20}(?:错|忘|卡|不会|不懂)|我.{0,20}(?:卡在|不会|不懂)", compact)
    habit = re.search(r"我(?:通常|一般|每天|习惯).{1,80}", compact)
    commitment = re.search(r"我(?:打算|准备|计划|承诺).{1,80}", compact)
    if not any((explicit, preference, difficulty, habit, commitment)):
        return None

    if preference:
        memory_type = "learning_preference"
    elif difficulty:
        memory_type = "learning_difficulty"
    elif habit:
        memory_type = "study_habit"
    elif commitment:
        memory_type = "commitment"
    else:
        memory_type = "other"

    content = re.sub(r"^(?:请)?记住[：,:，\s]*", "", compact).strip("。 ")
    if content.startswith("我"):
        content = "学生" + content[1:]
    return MemoryCandidate(
        memory_type=memory_type,
        subject=_subject(content),
        content=content,
        importance=5 if explicit else 4,
        confidence=0.95 if explicit else 0.88,
    )


def select_relevant_memories(memories: Sequence[StudentMemory], query: str) -> list[StudentMemory]:
    query_subjects = {subject for subject in SUBJECTS if subject in query}
    query_chars = {query[index:index + 2] for index in range(max(0, len(query) - 1))}

    def score(memory: StudentMemory) -> float:
        value = memory.importance * 2 + memory.confidence
        if memory.subject and memory.subject in query_subjects:
            value += 8
        memory_chars = {memory.content[index:index + 2] for index in range(max(0, len(memory.content) - 1))}
        value += min(5, len(query_chars & memory_chars))
        return value

    return sorted(memories, key=score, reverse=True)[:MEMORY_RETRIEVAL_LIMIT]


class MemoryService:
    def __init__(self, repository: Repository, provider: AIProvider):
        self.repository = repository
        self.provider = provider

    async def refresh(self, user_id: str, conversation_id: str) -> None:
        if not await self.repository.get_memory_enabled(user_id):
            return
        messages = await self.repository.list_messages(user_id, conversation_id)
        if not messages:
            return

        latest_user = next((message for message in reversed(messages) if message.role == "user"), None)
        if latest_user:
            candidate = extract_explicit_memory(latest_user.content)
            if candidate:
                await self.repository.upsert_memory(
                    user_id, candidate, conversation_id, latest_user.id,
                )

        current = await self.repository.get_conversation_summary(user_id, conversation_id)
        processed = current.processed_message_count if current else 0
        if len(messages) - processed < MEMORY_BATCH_SIZE:
            return

        batch = messages[processed:processed + MEMORY_BATCH_LIMIT]
        payload = {
            "existing_summary": current.summary if current else "",
            "messages": [
                {"id": message.id, "role": message.role, "content": message.content[:600]}
                for message in batch
            ],
        }
        try:
            result = await self.provider.generate_json(
                MEMORY_SYSTEM_PROMPT,
                json.dumps(payload, ensure_ascii=False),
                "student_memory_update",
                MEMORY_SCHEMA,
                max_output_tokens=600,
                safety_identifier=build_safety_identifier(user_id),
            )
            summary = str(result.get("summary", "")).strip()[:1200]
            if summary:
                await self.repository.save_conversation_summary(
                    user_id, conversation_id, summary, processed + len(batch),
                )
            for raw in result.get("memories", [])[:8]:
                try:
                    memory = MemoryCandidate.model_validate(raw)
                except ValidationError:
                    continue
                await self.repository.upsert_memory(user_id, memory, conversation_id, None)
        except Exception:
            # Memory maintenance is non-critical and must never break Tutor chat.
            logger.exception("Failed to refresh student memory")
