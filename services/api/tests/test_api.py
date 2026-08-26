import os
import tempfile
from pathlib import Path

os.environ["APP_ENV"] = "development"
os.environ["ALLOW_DEMO_AUTH"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_PATH"] = str(Path(tempfile.gettempdir()) / "haidongqing-api-test.db")

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app, get_learning_service, get_repository, get_tutor_service


def setup_module():
    get_settings.cache_clear(); get_repository.cache_clear(); get_tutor_service.cache_clear(); get_learning_service.cache_clear()
    path = Path(os.environ["DATABASE_PATH"])
    if path.exists(): path.unlink()


def teardown_module():
    path = Path(os.environ["DATABASE_PATH"])
    if path.exists(): path.unlink()


def test_complete_demo_flow_and_isolation():
    first = {"Authorization": "Bearer demo:demo-student-1"}
    second = {"Authorization": "Bearer demo:demo-student-2"}
    profile = {"nickname": "小明", "grade": "高二", "weakest_subject": "数学", "target_university": "浙江大学", "daily_study_minutes": 90}
    with TestClient(app) as client:
        assert client.put("/api/v1/profile", headers=first, json=profile).status_code == 200
        response = client.post("/api/v1/tutor/chat", headers=first, json={"message": "我今天应该先学什么？"})
        assert response.status_code == 200
        assert "小明" in response.json()["message"]["content"]
        history = client.get("/api/v1/tutor/conversation", headers=first).json()
        assert len(history["messages"]) == 2
        assert client.get("/api/v1/tutor/conversation", headers=second).json()["messages"] == []


def test_rejects_missing_token():
    with TestClient(app) as client:
        assert client.get("/api/v1/profile").status_code == 401


def test_v02_goal_loop():
    headers = {"Authorization": "Bearer demo:demo-goal-loop"}
    with TestClient(app) as client:
        assert client.put("/api/v1/profile", headers=headers, json={"nickname": "小青", "grade": "高二", "daily_study_minutes": 90, "target_university": "浙江大学"}).status_code == 200
        exams = [
            ("三月月考", "2026-03-01", 90, 110),
            ("四月月考", "2026-04-01", 99, 115),
            ("五月月考", "2026-05-01", 105, 118),
        ]
        for name, exam_date, math_score, english_score in exams:
            response = client.post("/api/v1/exams", headers=headers, json={"exam_name": name, "exam_date": exam_date, "total_score": math_score + english_score, "rank": 50, "total_students": 600, "subjects": [{"subject": "数学", "score": math_score, "full_score": 150}, {"subject": "英语", "score": english_score, "full_score": 150}]})
            assert response.status_code == 201
        goal = {"title": "冲刺浙江大学", "target_university": "浙江大学", "target_major": "计算机科学", "target_total_score": 650, "target_rank": 30, "subject_targets": [{"subject": "数学", "target_score": 127.5, "full_score": 150}, {"subject": "英语", "target_score": 120, "full_score": 150}]}
        assert client.put("/api/v1/learning-goal", headers=headers, json=goal).status_code == 200
        dashboard = client.get("/api/v1/learning/dashboard", headers=headers)
        assert dashboard.status_code == 200
        assert dashboard.json()["gaps"][0]["subject"] == "数学"
        assert dashboard.json()["gaps"][0]["current_rate"] == 66.8
        plan = client.post("/api/v1/learning/plan", headers=headers, json={}).json()
        assert len(plan) == 14
        today_task = next(task for task in plan if task["scheduled_date"] == str(__import__("datetime").date.today()))
        updated = client.patch(f"/api/v1/study-tasks/{today_task['id']}", headers=headers, json={"status": "completed", "actual_minutes": today_task["estimated_minutes"], "result_note": "完成"})
        assert updated.status_code == 200
        refreshed = client.get("/api/v1/learning/dashboard", headers=headers).json()
        assert refreshed["task_completion_rate"] > 0
        assert refreshed["goal_achievement_index"] > 0
        review = client.post("/api/v1/learning/review", headers=headers)
        assert review.status_code == 200
        assert "任务完成率" in review.json()["summary"]
        other = {"Authorization": "Bearer demo:demo-other-goal"}
        assert client.get("/api/v1/exams", headers=other).json() == []


def test_v03_learning_memory_and_controls():
    headers = {"Authorization": "Bearer demo:demo-memory"}
    other = {"Authorization": "Bearer demo:demo-memory-other"}
    with TestClient(app) as client:
        assert client.put("/api/v1/profile", headers=headers, json={"nickname": "小忆", "grade": "高二", "weakest_subject": "数学"}).status_code == 200
        initial = client.get("/api/v1/tutor/memory", headers=headers).json()
        assert initial == {"enabled": True, "conversation_summary": None, "memories": []}

        response = client.post("/api/v1/tutor/chat", headers=headers, json={"message": "请记住，我学习数学时更喜欢先看例题再自己练习。"})
        assert response.status_code == 200
        memory = client.get("/api/v1/tutor/memory", headers=headers).json()
        assert len(memory["memories"]) == 1
        assert memory["memories"][0]["memory_type"] == "learning_preference"
        assert memory["memories"][0]["subject"] == "数学"

        personalized = client.post("/api/v1/tutor/chat", headers=headers, json={"message": "数学这一科应该怎么复习？"})
        assert personalized.status_code == 200
        assert "我还记得" in personalized.json()["message"]["content"]

        disabled = client.put("/api/v1/tutor/memory/settings", headers=headers, json={"enabled": False}).json()
        assert disabled["enabled"] is False
        client.post("/api/v1/tutor/chat", headers=headers, json={"message": "请记住，我每天晚上背英语。"})
        unchanged = client.get("/api/v1/tutor/memory", headers=headers).json()
        assert len(unchanged["memories"]) == 1
        assert client.get("/api/v1/tutor/memory", headers=other).json()["memories"] == []

        memory_id = unchanged["memories"][0]["id"]
        assert client.delete(f"/api/v1/tutor/memory/{memory_id}", headers=headers).status_code == 204
        assert client.get("/api/v1/tutor/memory", headers=headers).json()["memories"] == []


def test_v03_rolling_summary_batches_messages():
    headers = {"Authorization": "Bearer demo:demo-summary"}
    with TestClient(app) as client:
        assert client.put("/api/v1/profile", headers=headers, json={"nickname": "小结", "grade": "高一"}).status_code == 200
        for index in range(6):
            response = client.post("/api/v1/tutor/chat", headers=headers, json={"message": f"这是第{index + 1}次学习复盘。"})
            assert response.status_code == 200
        overview = client.get("/api/v1/tutor/memory", headers=headers).json()
        assert overview["conversation_summary"]
        assert "第6次学习复盘" in overview["conversation_summary"]
        assert client.delete("/api/v1/tutor/memory", headers=headers).status_code == 204
        cleared = client.get("/api/v1/tutor/memory", headers=headers).json()
        assert cleared["conversation_summary"] is None
