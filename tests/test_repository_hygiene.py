from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def is_ignored(path: str) -> bool:
    result = subprocess.run(
        ["git", "check-ignore", "-q", path],
        cwd=ROOT,
        check=False,
    )
    return result.returncode == 0


def test_runtime_and_secret_paths_are_ignored():
    paths = [
        ".env",
        ".codebuddy_creds/example.json",
        "accounts/account_1/user-state.json",
        "antigravity-proxy/accounts.json",
        "antigravity-data/accounts.json",
        "antigravity-home/token-cache.json",
        "remote_status.json",
        "one-api.db",
        "logs/proxy.log",
        "diag_shot_full.png",
        "scratch_cloud_footer.js",
        "new-api.exe",
    ]
    assert all(is_ignored(path) for path in paths)
