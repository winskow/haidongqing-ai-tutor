import httpx
from typing import Any

from .base import AIProvider, AITextResponse, AIUsage, ContentSafetyError


class OpenAIProvider(AIProvider):
    def __init__(self, api_key: str, model: str, moderation_model: str = "omni-moderation-latest"):
        self.api_key = api_key
        self.model = model
        self.moderation_model = moderation_model

    @property
    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    async def _is_flagged(self, client: httpx.AsyncClient, text: str) -> bool:
        response = await client.post(
            "https://api.openai.com/v1/moderations",
            headers=self._headers,
            json={"model": self.moderation_model, "input": text},
        )
        response.raise_for_status()
        results = response.json().get("results", [])
        if not results:
            raise RuntimeError("Moderation provider returned no result")
        return any(bool(result.get("flagged")) for result in results)

    async def _create(self, payload: dict[str, Any], safety_identifier: str | None = None) -> AITextResponse:
        if safety_identifier:
            payload["safety_identifier"] = safety_identifier
        async with httpx.AsyncClient(timeout=45) as client:
            if await self._is_flagged(client, str(payload.get("input", ""))):
                raise ContentSafetyError("这条消息未通过安全检查，请修改后重试")
            response = await client.post(
                "https://api.openai.com/v1/responses",
                headers=self._headers,
                json=payload,
            )
            response.raise_for_status()
            response_payload = response.json()
            output_text = response_payload.get("output_text", "")
            if not output_text:
                for item in response_payload.get("output", []):
                    for content in item.get("content", []):
                        if content.get("type") == "output_text":
                            output_text = content.get("text", "")
                            break
                    if output_text:
                        break
            if not output_text:
                raise RuntimeError("AI provider returned no text")
            if await self._is_flagged(client, output_text):
                raise ContentSafetyError("Tutor 回答未通过安全检查，请换一种问法")
            usage_payload = response_payload.get("usage") or {}
            usage = None
            if "input_tokens" in usage_payload and "output_tokens" in usage_payload:
                usage = AIUsage(
                    input_tokens=max(int(usage_payload["input_tokens"]), 0),
                    output_tokens=max(int(usage_payload["output_tokens"]), 0),
                )
            return AITextResponse(text=output_text, usage=usage)

    async def generate_response(self, system_prompt: str, user_message: str, max_output_tokens: int = 800, safety_identifier: str | None = None) -> str:
        result = await self.generate_response_with_usage(system_prompt, user_message, max_output_tokens, safety_identifier)
        return result.text

    async def generate_response_with_usage(self, system_prompt: str, user_message: str, max_output_tokens: int = 800, safety_identifier: str | None = None) -> AITextResponse:
        return await self._create({
            "model": self.model,
            "instructions": system_prompt,
            "input": user_message,
            "max_output_tokens": max_output_tokens,
            "store": False,
        }, safety_identifier)

    async def generate_json(
        self,
        system_prompt: str,
        user_message: str,
        schema_name: str,
        schema: dict[str, Any],
        max_output_tokens: int = 600,
        safety_identifier: str | None = None,
    ) -> dict[str, Any]:
        import json

        result = await self._create({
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
        }, safety_identifier)
        return json.loads(result.text)
