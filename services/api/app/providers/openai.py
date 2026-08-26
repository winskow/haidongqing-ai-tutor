import httpx
from typing import Any

from .base import AIProvider


class OpenAIProvider(AIProvider):
    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

    async def _create(self, payload: dict[str, Any]) -> str:
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(
                "https://api.openai.com/v1/responses",
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json=payload,
            )
        response.raise_for_status()
        payload = response.json()
        if payload.get("output_text"):
            return payload["output_text"]
        for item in payload.get("output", []):
            for content in item.get("content", []):
                if content.get("type") == "output_text":
                    return content.get("text", "")
        raise RuntimeError("AI provider returned no text")

    async def generate_response(self, system_prompt: str, user_message: str, max_output_tokens: int = 800) -> str:
        return await self._create({
            "model": self.model,
            "instructions": system_prompt,
            "input": user_message,
            "max_output_tokens": max_output_tokens,
            "store": False,
        })

    async def generate_json(
        self,
        system_prompt: str,
        user_message: str,
        schema_name: str,
        schema: dict[str, Any],
        max_output_tokens: int = 600,
    ) -> dict[str, Any]:
        import json

        text = await self._create({
            "model": self.model,
            "instructions": system_prompt,
            "input": user_message,
            "max_output_tokens": max_output_tokens,
            "store": False,
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": schema_name,
                    "strict": True,
                    "schema": schema,
                }
            },
        })
        return json.loads(text)
