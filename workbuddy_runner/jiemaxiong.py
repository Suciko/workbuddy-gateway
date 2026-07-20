"""Client for the documented-by-frontend Jiemaxiong receiver API."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

import requests

from .models import PhoneLease


DOMAINS = (
    "https://119.91.95.195:81/",
    "https://api.jiemaxiong.com/",
    "https://api1.jiema666.top/",
)
CARD_TYPE = 2


class ProviderError(RuntimeError):
    pass


class PhoneUnavailable(ProviderError):
    pass


@dataclass(frozen=True)
class Project:
    project_id: str
    name: str


class JiemaxiongClient:
    lease_type = PhoneLease

    def __init__(
        self,
        card_key: str,
        session=None,
        sleep: Callable[[float], None] = time.sleep,
        max_polls: int = 30,
        phone_type: int = 1,
    ):
        self.card_key = card_key.strip()
        self.session = session or requests.Session()
        self.sleep = sleep
        self.max_polls = max_polls
        self.card_type = CARD_TYPE
        self.phone_type = phone_type
        self.base_url = ""
        self.token = ""

    def authenticate(self) -> None:
        if not self.card_key:
            raise ProviderError("接码熊卡密为空")
        for domain in DOMAINS:
            try:
                payload = self.session.get(domain + "api2", timeout=15).json()
            except Exception:
                continue
            if payload.get("code") == 200 and payload.get("msg") == "ok":
                self.base_url = domain
                break
        if not self.base_url:
            raise ProviderError("接码熊服务不可用")
        result = self._post("api/login", {"user": self.card_key}, authorized=False)
        token = (result.get("data") or {}).get("auth")
        if result.get("code") != 0 or not token:
            raise ProviderError(result.get("message") or "接码熊登录失败")
        self.token = token

    def find_workbuddy_project(self) -> Project:
        self._ensure_authenticated()
        result = self._post(f"api/serach?cardType={self.card_type}", {"key": "腾讯科技"})
        self._ensure_success(result)
        items = (result.get("data") or {}).get("itemlist") or []
        for item in items:
            name = str(item.get("item_name") or "")
            if "腾讯科技" in name or "workbuddy" in name.lower():
                return Project(project_id=str(item["item_id"]), name=name)
        raise ProviderError("未找到腾讯科技 WorkBuddy 项目")

    def acquire_phone(self, project: Project) -> PhoneLease:
        self._ensure_authenticated()
        result = self._post(
            f"api/getPhone?cardType={self.card_type}",
            {"id": project.project_id, "name": project.name, "type": self.phone_type, "phone": "", "pre": "", "igblack": False},
        )
        self._ensure_success(result)
        data = result.get("data") or {}
        phone = str(data.get("phone") or "")
        if not phone:
            raise PhoneUnavailable("接码熊未返回可用虚卡")
        return PhoneLease(comid=str(data.get("comid") or ""), project_id=project.project_id, phone=phone)

    def wait_for_sms(self, lease: PhoneLease):
        self._ensure_authenticated()
        for _ in range(self.max_polls):
            result = self._post(
                f"api/getSms?cardType={self.card_type}",
                {"comid": lease.comid, "id": lease.project_id, "phone": lease.phone},
            )
            self._ensure_success(result)
            data = result.get("data")
            if data:
                return data
            self.sleep(2)
        return None

    def block(self, lease: PhoneLease) -> None:
        self._ensure_success(self._post("api/block", {"id": lease.project_id, "phone": lease.phone}))

    def release(self, lease: PhoneLease) -> None:
        self._ensure_success(self._post("api/outPhone", {"id": lease.project_id, "phone": lease.phone}))

    def _post(self, path: str, data: dict, authorized: bool = True) -> dict:
        headers = {"Authorization": self.token} if authorized else None
        response = self.session.post(self.base_url + path, headers=headers, json=data, timeout=20)
        if response.status_code >= 500:
            raise ProviderError("接码熊服务错误")
        return response.json()

    def _ensure_authenticated(self) -> None:
        if not self.token:
            self.authenticate()

    @staticmethod
    def _ensure_success(result: dict) -> None:
        if result.get("code") != 0:
            raise ProviderError(result.get("message") or "接码熊请求失败")
