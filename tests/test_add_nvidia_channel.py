import pytest

import add_nvidia_channel


def test_resolve_nvidia_api_key_reads_environment(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-placeholder")

    assert add_nvidia_channel.resolve_nvidia_api_key() == "nvapi-test-placeholder"


def test_resolve_nvidia_api_key_rejects_missing_value(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)

    with pytest.raises(ValueError, match="NVIDIA_API_KEY"):
        add_nvidia_channel.resolve_nvidia_api_key()
