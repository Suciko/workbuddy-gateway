"""Small DPAPI-backed secret store for the local receiver card key."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from pathlib import Path
from typing import Callable


class SecretStore:
    def __init__(
        self,
        path: Path,
        protector: Callable[[bytes], bytes],
        unprotector: Callable[[bytes], bytes],
    ) -> None:
        self.path = Path(path)
        self.protector = protector
        self.unprotector = unprotector

    def save(self, secret: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_bytes(self.protector(secret.encode("utf-8")))

    def load(self) -> str | None:
        if not self.path.exists():
            return None
        return self.unprotector(self.path.read_bytes()).decode("utf-8")


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _to_blob(data: bytes):
    buffer = ctypes.create_string_buffer(data)
    return _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte))), buffer


class WindowsDpapi:
    """Protect bytes for the current Windows user without storing a key."""

    def __init__(self) -> None:
        if os.name != "nt":
            raise OSError("Windows DPAPI is only available on Windows")
        self.crypt32 = ctypes.windll.crypt32
        self.kernel32 = ctypes.windll.kernel32

    def protect(self, data: bytes) -> bytes:
        input_blob, _buffer = _to_blob(data)
        output_blob = _DataBlob()
        if not self.crypt32.CryptProtectData(
            ctypes.byref(input_blob), None, None, None, None, 0, ctypes.byref(output_blob)
        ):
            raise ctypes.WinError()
        try:
            return ctypes.string_at(output_blob.pbData, output_blob.cbData)
        finally:
            self.kernel32.LocalFree(output_blob.pbData)

    def unprotect(self, data: bytes) -> bytes:
        input_blob, _buffer = _to_blob(data)
        output_blob = _DataBlob()
        if not self.crypt32.CryptUnprotectData(
            ctypes.byref(input_blob), None, None, None, None, 0, ctypes.byref(output_blob)
        ):
            raise ctypes.WinError()
        try:
            return ctypes.string_at(output_blob.pbData, output_blob.cbData)
        finally:
            self.kernel32.LocalFree(output_blob.pbData)
