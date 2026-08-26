import json
from abc import ABC, abstractmethod
from typing import Any


class AIProvider(ABC):
    @abstractmethod
    async def generate_response(self, system_prompt: str, user_message: str, max_output_tokens: int = 800) -> str:
        """Generate one Tutor response without exposing provider details to business logic."""

    async def generate_json(
        self,
        system_prompt: str,
        user_message: str,
        schema_name: str,
        schema: dict[str, Any],
        max_output_tokens: int = 600,
    ) -> dict[str, Any]:
        """Generate structured data; providers may override this with native schema enforcement."""
        text = await self.generate_response(system_prompt, user_message, max_output_tokens)
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0]
        return json.loads(cleaned)
