import json
import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


class ContentSafetyError(Exception):
    """Raised when user input or model output is blocked by content moderation."""


@dataclass(frozen=True)
class AIUsage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class AITextResponse:
    text: str
    usage: AIUsage | None = None


class AIProvider(ABC):
    @abstractmethod
    async def generate_response(self, system_prompt: str, user_message: str, max_output_tokens: int = 800, safety_identifier: str | None = None) -> str:
        """Generate one Tutor response without exposing provider details to business logic."""

    async def generate_response_with_usage(self, system_prompt: str, user_message: str, max_output_tokens: int = 800, safety_identifier: str | None = None) -> AITextResponse:
        text = await self.generate_response(system_prompt, user_message, max_output_tokens, safety_identifier)
        return AITextResponse(text=text)

    async def generate_json(
        self,
        system_prompt: str,
        user_message: str,
        schema_name: str,
        schema: dict[str, Any],
        max_output_tokens: int = 600,
        safety_identifier: str | None = None,
    ) -> dict[str, Any]:
        """Generate structured data; providers may override this with native schema enforcement."""
        text = await self.generate_response(system_prompt, user_message, max_output_tokens, safety_identifier)
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0]
        return json.loads(cleaned)


def build_safety_identifier(user_id: str) -> str:
    """Create a stable, non-identifying per-user value for provider abuse controls."""
    return hashlib.sha256(user_id.encode("utf-8")).hexdigest()
