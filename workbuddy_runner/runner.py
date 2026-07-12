"""One-number workflow that keeps provider, browser and import effects separate."""

from __future__ import annotations

from .models import FailureCode, RunResult, RunStage


class SingleAccountRunner:
    def __init__(self, provider, driver, inspector, importer, on_stage=None, stats=None):
        self.provider = provider
        self.driver = driver
        self.inspector = inspector
        self.importer = importer
        self.on_stage = on_stage or (lambda _stage, _detail="": None)
        self.stats = stats

    def run(self) -> RunResult:
        lease = None
        try:
            self.on_stage(RunStage.ACQUIRING_PHONE)
            lease = self.provider.acquire_phone(self.provider.find_workbuddy_project())
            self.on_stage(RunStage.REQUESTING_SMS)
            self.driver.request_sms(lease.phone)
            self.on_stage(RunStage.WAITING_FOR_SMS)
            sms = self.provider.wait_for_sms(lease)
            if not sms or not sms.get("sms"):
                self.provider.block(lease)
                return self._failed(FailureCode.NO_SMS, lease.phone)
            self.on_stage(RunStage.SUBMITTING_SMS)
            self.driver.submit_sms(str(sms["sms"]))
            self.driver.confirm_final_step()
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
                return self._failed(FailureCode.IMPORT_ERROR, lease.phone)
            self.on_stage(RunStage.COMPLETE)
            return RunResult(stage=RunStage.COMPLETE, phone=lease.phone)
        except Exception as exc:
            return self._failed(FailureCode.PROVIDER_ERROR, lease.phone if lease else None, str(exc))
        finally:
            if lease is not None:
                try:
                    self.provider.release(lease)
                except Exception:
                    pass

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
