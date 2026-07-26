from workbuddy_runner.models import FailureCode, PhoneLease, mask_phone


def test_mask_phone_keeps_only_prefix_and_suffix():
    assert mask_phone("13800138000") == "138****8000"


def test_phone_lease_carries_provider_identifiers():
    lease = PhoneLease(comid="lease-1", project_id="project-1", phone="13800138000")

    assert lease.phone == "13800138000"
    assert FailureCode.NO_SMS.value == "no_sms"
