from dataclasses import dataclass
from enum import Enum
from typing import Optional


class FailureCode(str, Enum):
    NO_SMS = "no_sms"
    PHONE_REJECTED = "phone_rejected"
    VERIFICATION_FAILED = "verification_failed"
    OAUTH_EXPIRED = "oauth_expired"
    ALREADY_IMPORTED = "already_imported"
    QUOTA_EMPTY = "quota_empty"
    PROVIDER_ERROR = "provider_error"
    IMPORT_ERROR = "import_error"


class RunStage(str, Enum):
    READY = "ready"
    WAITING_FOR_OAUTH = "waiting_for_oauth"
    ACQUIRING_PHONE = "acquiring_phone"
    REQUESTING_SMS = "requesting_sms"
    WAITING_FOR_SMS = "waiting_for_sms"
    SUBMITTING_SMS = "submitting_sms"
    VERIFYING_ACCOUNT = "verifying_account"
    IMPORTING = "importing"
    COMPLETE = "complete"
    FAILED = "failed"


@dataclass(frozen=True)
class PhoneLease:
    comid: str
    project_id: str
    phone: str


@dataclass(frozen=True)
class RunResult:
    stage: RunStage
    phone: Optional[str] = None
    failure: Optional[FailureCode] = None
    detail: str = ""

    @classmethod
    def failed(cls, failure: FailureCode, phone: Optional[str] = None, detail: str = ""):
        return cls(stage=RunStage.FAILED, phone=phone, failure=failure, detail=detail)


def mask_phone(value: str) -> str:
    return value if len(value) < 7 else f"{value[:3]}****{value[-4:]}"
