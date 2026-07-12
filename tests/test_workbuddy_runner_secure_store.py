from workbuddy_runner.secure_store import SecretStore, WindowsDpapi


def test_secret_store_persists_only_protected_bytes(tmp_path):
    store = SecretStore(
        tmp_path / "provider.bin",
        protector=lambda value: b"x" + value,
        unprotector=lambda value: value[1:],
    )

    store.save("card-secret")

    assert (tmp_path / "provider.bin").read_bytes() == b"xcard-secret"
    assert store.load() == "card-secret"


def test_windows_dpapi_round_trips_without_plaintext():
    dpapi = WindowsDpapi()

    protected = dpapi.protect(b"card-secret")

    assert protected != b"card-secret"
    assert dpapi.unprotect(protected) == b"card-secret"
