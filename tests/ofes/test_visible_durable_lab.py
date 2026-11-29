from weavien.ofes.visible_lab import run_visible_durability_suite


def test_visible_durable_autonomy_lab_runs_real_python_experiments():
    result = run_visible_durability_suite()
    assert result["ok"] is True
    assert result["passed"] == 5
    assert result["failed"] == 0
    assert {item["name"] for item in result["results"]} == {
        "持久化检查点",
        "旧快照防重放",
        "HMAC 篡改检测",
        "新版元数据完整性",
        "跨进程并发序号",
    }
