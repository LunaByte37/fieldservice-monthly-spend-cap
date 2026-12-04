import hashlib
import hmac

from src.fieldservice_spend import WorkOrderRequest, decide_spend, verify_webhook


def test_cap_rejects_work_order_before_photo_review() -> None:
    work_order = WorkOrderRequest("WO-7", 2, "onsite", True, 201.0)

    result = decide_spend(work_order, hard_cap_usd=200.0)

    assert result.accepted is False
    assert result.reason == "monthly hard cap reached before photo review"


def test_webhook_signature_is_verified() -> None:
    secret = "test-secret"
    body = b'{"event":"account.updated"}'
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

    assert verify_webhook(secret, body, signature)
