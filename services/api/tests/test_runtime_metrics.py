from app.runtime_metrics import RuntimeMetrics


def test_runtime_metrics_aggregate_status_and_latency_without_request_details():
    clock_values = iter((100.0, 100.5))
    metrics = RuntimeMetrics(monotonic=lambda: next(clock_values))

    metrics.begin_request()
    metrics.begin_request()
    metrics.complete_request(200, 0.1)
    metrics.complete_request(503, 0.3)
    snapshot = metrics.snapshot()

    assert snapshot["uptime_seconds"] == 0.5
    assert snapshot["active_requests"] == 0
    assert snapshot["total_requests"] == 2
    assert snapshot["responses_2xx"] == 1
    assert snapshot["responses_3xx"] == 0
    assert snapshot["responses_4xx"] == 0
    assert snapshot["responses_5xx"] == 1
    assert snapshot["average_duration_ms"] == 200.0
    assert snapshot["max_duration_ms"] == 300.0
    assert "path" not in snapshot
    assert "user" not in snapshot
