from workbuddy_runner.stats import FailureStats


def test_failure_stats_aggregates_codes_without_storing_full_phone(tmp_path):
    stats = FailureStats(tmp_path / "stats.jsonl")
    stats.record(channel=2, phone="16750839795", code="no_sms", waited_seconds=60)
    stats.record(channel=2, phone="16750839795", code="verification_failed", waited_seconds=8)

    summary = stats.summary()

    assert summary["total"] == 2
    assert summary["codes"] == {"no_sms": 1, "verification_failed": 1}
    assert "16750839795" not in (tmp_path / "stats.jsonl").read_text(encoding="utf-8")
