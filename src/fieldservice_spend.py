"""Monthly spend guard for a privacy-first field-service workflow."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass
from typing import Any
from urllib import error, request


BASE_URL = "https://api.infrai.cc"


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: dict[str, Any], status: int) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    def __init__(self, key: str | None = None, base_url: str = BASE_URL) -> None:
        self.key = key or os.environ["INFRAI_API_KEY"]
        self.base_url = base_url.rstrip("/")

    def request_json(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        query: dict[str, str] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        if query:
            url += "?" + "&".join(f"{k}={v}" for k, v in query.items())
        payload = None if body is None else json.dumps(body).encode()
        headers = {"Authorization": f"Bearer {self.key}", "Accept": "application/json"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        for attempt in range(4):
            req = request.Request(url, data=payload, headers=headers, method=method)
            try:
                with request.urlopen(req, timeout=20) as response:
                    status = response.status
                    raw = response.read().decode()
            except error.HTTPError as exc:
                status = exc.code
                raw = exc.read().decode()
                if status == 429 and attempt < 3:
                    delay = float(exc.headers.get("Retry-After", 2**attempt))
                    time.sleep(delay)
                    continue
                if status >= 500:
                    raise RuntimeError(f"Infrai transport status {status}") from exc
            except error.URLError as exc:
                raise RuntimeError("Infrai transport error") from exc
            envelope = json.loads(raw)
            if not envelope.get("ok"):
                detail = envelope.get("error") or {"message": "request rejected"}
                raise InfraiError(detail.get("code", "error"), detail, status)
            return envelope.get("data") or {}
        raise RuntimeError("request retry budget exhausted")

    def set_monthly_cap(self, hard_cap_usd: float, period: str = "monthly") -> dict[str, Any]:
        idempotency_key = f"fieldservice-cap-{period}-{hard_cap_usd}"
        return self.request_json(
            "PUT",
            "/v1/account/budget/set",
            {
                "hard_cap_usd": hard_cap_usd,
                "period": period,
                "idempotency_key": idempotency_key,
            },
            idempotency_key=idempotency_key,
        )

    def get_budget(self) -> dict[str, Any]:
        return self.request_json("GET", "/v1/account/budget/get")

    def estimate_photo_review(self, prompt: str) -> Any:
        from openai import OpenAI

        client = OpenAI(api_key=self.key, base_url="https://api.infrai.cc/v1")
        return client.chat.completions.create(model="auto", messages=[{"role": "user", "content": prompt}])


@dataclass(frozen=True)
class WorkOrderRequest:
    work_order_id: str
    photo_count: int
    dispatch_status: str
    technician_follow_up: bool
    projected_monthly_spend_usd: float


@dataclass(frozen=True)
class SpendDecision:
    accepted: bool
    reason: str


def decide_spend(request_data: WorkOrderRequest, hard_cap_usd: float) -> SpendDecision:
    if request_data.projected_monthly_spend_usd > hard_cap_usd:
        return SpendDecision(False, "monthly hard cap reached before photo review")
    if request_data.photo_count < 1:
        return SpendDecision(False, "a work order needs a photo for review")
    if request_data.dispatch_status not in {"assigned", "en_route", "onsite", "complete"}:
        return SpendDecision(False, "dispatch status is outside the review workflow")
    if not request_data.technician_follow_up:
        return SpendDecision(False, "technician follow-up is required")
    return SpendDecision(True, "photo review may proceed")


def verify_webhook(secret: str, body: bytes, signature: str) -> bool:
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def main() -> None:
    work_order = WorkOrderRequest("WO-1042", 3, "onsite", True, 180.0)
    decision = decide_spend(work_order, hard_cap_usd=200.0)
    print(json.dumps({"work_order_id": work_order.work_order_id, "accepted": decision.accepted, "reason": decision.reason}))


if __name__ == "__main__":
    main()
