from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_antigravity_binds_to_loopback_only():
    script = (ROOT / "start_all_proxies.sh").read_text(encoding="utf-8")

    assert "HOST=127.0.0.1 PORT=8002 node src/index.js" in script
