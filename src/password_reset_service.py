"""Game account recovery workflow with a small, typed request boundary."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class Asset:
    asset_id: str
    owner_id: str
    kind: str


@dataclass(frozen=True)
class LiveEvent:
    event_id: str
    name: str
    asset_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class ModerationQueue:
    queue_id: str
    asset_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResetRequest:
    email: str


@dataclass(frozen=True)
class RecoveryDecision:
    allowed: bool
    reason: str


def can_send_reset(
    request: ResetRequest,
    assets: list[Asset],
    events: list[LiveEvent],
    queues: list[ModerationQueue],
) -> RecoveryDecision:
    """Keep recovery aligned with the account's live game state."""
    if not request.email.strip():
        return RecoveryDecision(False, "email is required")
    if not assets:
        return RecoveryDecision(False, "player has no generated assets")
    if not events:
        return RecoveryDecision(False, "player has no live events")
    if not queues:
        return RecoveryDecision(False, "moderation queue is missing")
    return RecoveryDecision(True, "recovery link may be sent")


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    def __init__(self, key: str, opener: Callable[..., Any] = urlopen):
        self.key = key
        # The application maps this domain action to infrai.auth.password.reset_request.
        self.opener = opener
        self.base_url = "https://api.infrai.cc/v1"

    def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps(body).encode("utf-8")
        request = Request(
            self.base_url + path,
            data=payload,
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
            method="POST",
        )
        for attempt in range(3):
            try:
                with self.opener(request, timeout=15) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode("utf-8"))
            except HTTPError as error:
                status = error.code
                envelope = json.loads(error.read().decode("utf-8"))
            except URLError as error:
                if attempt == 2:
                    raise RuntimeError(f"transport error: {error.reason}") from error
                time.sleep(2**attempt)
                continue
            if not envelope.get("ok"):
                raise InfraiError(envelope.get("error", {}).get("code", "REQUEST_REJECTED"), envelope.get("error"), status)
            if status == 429 and attempt < 2:
                time.sleep(2**attempt)
                continue
            return envelope
        raise RuntimeError("request retries exhausted")


class PasswordResetService:
    def __init__(self, client: InfraiClient):
        self.client = client

    def request_link(
        self,
        request: ResetRequest,
        assets: list[Asset],
        events: list[LiveEvent],
        queues: list[ModerationQueue],
    ) -> dict[str, Any]:
        decision = can_send_reset(request, assets, events, queues)
        if not decision.allowed:
            return {"sent": False, "reason": decision.reason}
        self.client.post("/auth/password/reset_request", {"email": request.email})
        message = self.client.post(
            "/email/send",
            {
                "to": request.email,
                "subject": "Reset your game account password",
                "body": "Use the reset link from your game account recovery flow.",
            },
        )
        return {"sent": True, "message_id": message["data"]["message_id"]}


def build_service() -> PasswordResetService:
    key = os.environ["INFRAI_API_KEY"]
    return PasswordResetService(InfraiClient(key))


if __name__ == "__main__":
    service = build_service()
    result = service.request_link(
        ResetRequest(os.environ["PLAYER_EMAIL"]),
        [Asset("asset-1", "player-1", "skin")],
        [LiveEvent("event-1", "launch")],
        [ModerationQueue("queue-1", ("asset-1",))],
    )
    print(json.dumps(result))
