from password_reset_service import (
    Asset,
    InfraiClient,
    LiveEvent,
    ModerationQueue,
    PasswordResetService,
    ResetRequest,
    can_send_reset,
)


def test_recovery_requires_moderation_queue_before_email():
    request = ResetRequest("player@example.com")
    assets = [Asset("asset-1", "player-1", "skin")]
    events = [LiveEvent("event-1", "launch")]
    assert can_send_reset(request, assets, events, []) == type(can_send_reset(request, assets, events, []))(False, "moderation queue is missing")


def test_allowed_recovery_calls_both_capabilities_with_one_key():
    calls = []

    class Response:
        status = 200

        def read(self):
            return b'{"ok":true,"data":{"message_id":"msg-1"}}'

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def opener(request, timeout):
        calls.append((request.method, request.full_url, request.get_header("Authorization")))
        return Response()

    service = PasswordResetService(InfraiClient("test-key", opener))
    result = service.request_link(
        ResetRequest("player@example.com"),
        [Asset("asset-1", "player-1", "skin")],
        [LiveEvent("event-1", "launch")],
        [ModerationQueue("queue-1", ("asset-1",))],
    )
    assert result == {"sent": True, "message_id": "msg-1"}
    assert [url.rsplit("/v1", 1)[1] for _, url, _ in calls] == ["/auth/password/reset_request", "/email/send"]
    assert {key for _, _, key in calls} == {"Bearer test-key"}
