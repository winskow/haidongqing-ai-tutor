import asyncio

import httpx
import pytest

from app.repositories import RepositorySchemaError, SupabaseRepository


def test_supabase_readiness_checks_the_latest_required_columns():
    repository = SupabaseRepository("https://project.supabase.co", "test-service-key")
    calls: list[tuple[str, str]] = []

    async def fake_request(method: str, path: str, **_kwargs):
        calls.append((method, path))
        return []

    repository._request = fake_request  # type: ignore[method-assign]
    asyncio.run(repository.check_connection())

    assert calls == [("GET", "/ai_usage_daily?select=input_tokens,output_tokens&limit=1")]


@pytest.mark.parametrize("status_code", [400, 404])
def test_supabase_readiness_maps_missing_columns_to_a_safe_schema_error(status_code: int):
    repository = SupabaseRepository("https://project.supabase.co", "test-service-key")
    request = httpx.Request("GET", "https://project.supabase.co/rest/v1/ai_usage_daily")
    response = httpx.Response(status_code, request=request)

    async def fake_request(*_args, **_kwargs):
        raise httpx.HTTPStatusError("bad request", request=request, response=response)

    repository._request = fake_request  # type: ignore[method-assign]

    with pytest.raises(RepositorySchemaError, match="V0.44"):
        asyncio.run(repository.check_connection())
