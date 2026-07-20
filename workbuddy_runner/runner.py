"""One-number workflow that keeps provider, browser and import effects separate."""

from __future__ import annotations

from .models import FailureCode, RunResult, RunStage


class SingleAccountRunner:
    def __init__(self, provider, driver, inspector, importer, on_stage=None, stats=None, max_attempts: int = 100):
        self.provider = provider
        self.driver = driver
        self.inspector = inspector
        self.importer = importer
        self.on_stage = on_stage or (lambda _stage, _detail="": None)
        self.stats = stats
        self.max_attempts = max_attempts

    def run(self) -> RunResult:
        import time
        from .jiemaxiong import PhoneUnavailable, ProviderError
        
        lease = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                stage_detail = f"(尝试 {attempt}/{self.max_attempts})"
                self.on_stage(RunStage.ACQUIRING_PHONE, stage_detail)
                
                try:
                    project = self.provider.find_workbuddy_project()
                    lease = self.provider.acquire_phone(project)
                except PhoneUnavailable as exc:
                    self.on_stage(RunStage.ACQUIRING_PHONE, f"平台无号，5秒后重试... {stage_detail}")
                    time.sleep(5)
                    continue
                except ProviderError as exc:
                    return self._failed(FailureCode.PROVIDER_ERROR, None, str(exc))
                
                if attempt > 1 and hasattr(self.driver, "reset"):
                    self.driver.reset()
                
                self.on_stage(RunStage.REQUESTING_SMS, f"{lease.phone} {stage_detail}")
                self.driver.request_sms(lease.phone)
                self.on_stage(RunStage.WAITING_FOR_SMS, f"{lease.phone} {stage_detail}")
                sms = self.provider.wait_for_sms(lease)
                
                if not sms or not sms.get("sms"):
                    self.provider.block(lease)
                    self._failed(FailureCode.NO_SMS, lease.phone)
                    try:
                        self.provider.release(lease)
                    except Exception:
                        pass
                    lease = None
                    continue
                
                # 成功获取到验证码，向UI发送手机号和验证码细节，并填充到可见浏览器备用
                self.on_stage(RunStage.SUBMITTING_SMS, f"{lease.phone}:{sms['sms']}")
                self.driver.submit_sms(str(sms["sms"]))
                
                # 不再自动点击“登录”，让用户可以在默认浏览器中手动安全登录以绕过风控
                self.on_stage(RunStage.VERIFYING_ACCOUNT)
                account = self.inspector.wait_for_new_account()
                self.on_stage(RunStage.IMPORTING)
                imported = self.importer.accept_current_account(account)
                status = imported.get("status") if isinstance(imported, dict) else getattr(imported, "status", "")
                if status == "already_imported":
                    return self._failed(FailureCode.ALREADY_IMPORTED, lease.phone)
                if status == "quota_empty":
                    return self._failed(FailureCode.QUOTA_EMPTY, lease.phone)
                if status != "imported":
                    detail = imported.get("detail", "") if isinstance(imported, dict) else ""
                    return self._failed(FailureCode.IMPORT_ERROR, lease.phone, detail)
                
                self.on_stage(RunStage.COMPLETE)
                return RunResult(stage=RunStage.COMPLETE, phone=lease.phone)
            except Exception as exc:
                if lease is not None:
                    try:
                        self.provider.release(lease)
                    except Exception:
                        pass
                    lease = None
                
                if attempt < self.max_attempts:
                    self.on_stage(RunStage.ACQUIRING_PHONE, f"异常重试中: {exc} {stage_detail}")
                    time.sleep(2)
                    continue
                else:
                    return self._failed(FailureCode.PROVIDER_ERROR, lease.phone if lease else None, str(exc))
        else:
            return self._failed(FailureCode.NO_SMS, None, f"已达到最大自动换号重试次数 ({self.max_attempts}次)")

    def _failed(self, code: FailureCode, phone=None, detail: str = "") -> RunResult:
        if self.stats is not None and phone:
            try:
                self.stats.record(
                    channel=getattr(self.provider, "card_type", 2),
                    phone=phone,
                    code=code.value,
                    waited_seconds=self._waited_seconds(code),
                )
            except Exception:
                pass
        return RunResult.failed(code, phone, detail)

    def _waited_seconds(self, code: FailureCode) -> int:
        if code is FailureCode.NO_SMS:
            return getattr(self.provider, "max_polls", 30) * 2
        return 0
