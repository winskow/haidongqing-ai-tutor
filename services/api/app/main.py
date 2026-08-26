import logging
from datetime import date
from functools import lru_cache

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from .auth import CurrentUser, get_current_user
from .config import Settings, get_settings
from .providers import MockProvider, OpenAIProvider
from .repositories import Repository, SQLiteRepository, SupabaseRepository
from .schemas import (
    ChatRequest, ChatResponse, Conversation, ExamInput, ExamRecord, GoalInput,
    LearningDashboard, LearningGoal, MemoryOverview, MemorySettingsUpdate,
    PlanRequest, Profile, ProfileInput, StudyTask, TaskUpdate, WeeklyReview,
)
from .learning import LearningService
from .tutor import TutorService

logger = logging.getLogger(__name__)
settings = get_settings()
app = FastAPI(title="海冬青升学 AI API", version="0.3.0", docs_url="/docs" if settings.app_env == "development" else None)
app.add_middleware(CORSMiddleware, allow_origins=[origin.strip() for origin in settings.allowed_origins.split(",")], allow_credentials=True, allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])


@lru_cache
def get_repository() -> Repository:
    if settings.supabase_configured:
        return SupabaseRepository(settings.supabase_url, settings.supabase_service_role_key)
    return SQLiteRepository(settings.database_file)


@lru_cache
def get_tutor_service() -> TutorService:
    provider_name = settings.ai_provider.lower()
    if provider_name == "openai" and settings.openai_api_key:
        provider = OpenAIProvider(settings.openai_api_key, settings.openai_model)
    else:
        if provider_name != "mock":
            logger.warning("AI provider '%s' is unavailable; falling back to MockProvider", provider_name)
        provider = MockProvider()
    return TutorService(get_repository(), provider)


@lru_cache
def get_learning_service() -> LearningService:
    return LearningService(get_repository())


@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.3.0", "ai_provider": type(get_tutor_service().provider).__name__, "data_store": type(get_repository()).__name__}


@app.put("/api/v1/profile", response_model=Profile)
async def save_profile(payload: ProfileInput, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    return await repository.upsert_profile(user.id, payload)


@app.get("/api/v1/profile", response_model=Profile)
async def read_profile(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    profile = await repository.get_profile(user.id)
    if not profile: raise HTTPException(status_code=404, detail="尚未建立学生档案")
    return profile


@app.post("/api/v1/exams", response_model=ExamRecord, status_code=201)
async def create_exam(payload: ExamInput, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    return await repository.create_exam(user.id, payload)


@app.get("/api/v1/exams", response_model=list[ExamRecord])
async def list_exams(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    return await repository.list_exams(user.id)


@app.put("/api/v1/learning-goal", response_model=LearningGoal)
async def save_learning_goal(payload: GoalInput, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    return await repository.upsert_goal(user.id, payload)


@app.get("/api/v1/learning-goal", response_model=LearningGoal)
async def read_learning_goal(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    goal = await repository.get_goal(user.id)
    if not goal: raise HTTPException(status_code=404, detail="尚未设置学习目标")
    return goal


@app.get("/api/v1/learning/dashboard", response_model=LearningDashboard)
async def learning_dashboard(user: CurrentUser = Depends(get_current_user), service: LearningService = Depends(get_learning_service)):
    return await service.dashboard(user.id)


@app.post("/api/v1/learning/plan", response_model=list[StudyTask])
async def generate_learning_plan(payload: PlanRequest, user: CurrentUser = Depends(get_current_user), service: LearningService = Depends(get_learning_service)):
    try:
        return await service.generate_plan(user.id, payload.start_date)
    except LookupError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.patch("/api/v1/study-tasks/{task_id}", response_model=StudyTask)
async def update_study_task(task_id: str, payload: TaskUpdate, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    try:
        return await repository.update_task(user.id, task_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/v1/learning/review", response_model=WeeklyReview)
async def create_weekly_review(user: CurrentUser = Depends(get_current_user), service: LearningService = Depends(get_learning_service)):
    return await service.create_review(user.id)


@app.get("/api/v1/tutor/conversation", response_model=Conversation)
async def read_conversation(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    conversation_id, title = await repository.get_or_create_conversation(user.id)
    messages = await repository.list_messages(user.id, conversation_id)
    return Conversation(id=conversation_id, title=title, messages=messages)


@app.get("/api/v1/tutor/memory", response_model=MemoryOverview)
async def read_memory(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    conversation_id, _ = await repository.get_or_create_conversation(user.id)
    summary = await repository.get_conversation_summary(user.id, conversation_id)
    return MemoryOverview(
        enabled=await repository.get_memory_enabled(user.id),
        conversation_summary=summary.summary or None if summary else None,
        memories=await repository.list_memories(user.id),
    )


@app.put("/api/v1/tutor/memory/settings", response_model=MemoryOverview)
async def update_memory_settings(payload: MemorySettingsUpdate, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    conversation_id, _ = await repository.get_or_create_conversation(user.id)
    summary = await repository.get_conversation_summary(user.id, conversation_id)
    messages = await repository.list_messages(user.id, conversation_id)
    await repository.save_conversation_summary(
        user.id, conversation_id, summary.summary if summary else "", len(messages),
    )
    await repository.set_memory_enabled(user.id, payload.enabled)
    return MemoryOverview(
        enabled=payload.enabled,
        conversation_summary=summary.summary or None if summary else None,
        memories=await repository.list_memories(user.id),
    )


@app.delete("/api/v1/tutor/memory", status_code=204)
async def clear_memory(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    await repository.clear_memories(user.id)


@app.delete("/api/v1/tutor/memory/{memory_id}", status_code=204)
async def delete_memory(memory_id: str, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    if not await repository.delete_memory(user.id, memory_id):
        raise HTTPException(status_code=404, detail="学习记忆不存在")


@app.post("/api/v1/tutor/chat", response_model=ChatResponse)
async def tutor_chat(payload: ChatRequest, background_tasks: BackgroundTasks, user: CurrentUser = Depends(get_current_user), service: TutorService = Depends(get_tutor_service)):
    try:
        conversation_id, message = await service.chat(user.id, payload.message, payload.conversation_id)
        background_tasks.add_task(service.refresh_memory, user.id, conversation_id)
        return ChatResponse(conversation_id=conversation_id, message=message)
    except LookupError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        logger.exception("AI or data provider request failed")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Tutor 暂时无法回答，请稍后重试") from exc
    except RuntimeError as exc:
        logger.exception("AI provider returned an invalid response")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Tutor 暂时无法回答，请稍后重试") from exc
