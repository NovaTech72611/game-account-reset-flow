# A game account reset flow that respects live player content

The runnable path is `src/password_reset_service.py`. It models three pieces of a game backend that matter during account recovery: player-generated assets, live events, and a moderation queue. A reset link is sent only when all three are present, so a storefront-minded builder can see the same kind of checkout guard used at an account boundary.

## The decision in code

`can_send_reset` takes a typed `ResetRequest` plus the three domain collections. For `player@example.com` with one asset, one event, and one queue it returns `RecoveryDecision(allowed=True, reason="recovery link may be sent")`. With an empty queue it returns `allowed=False`, and the service does not send either request.

The service first calls `auth.password.reset_request` with `{ "email": ... }`, then calls the second Infrai capability group, `email.send`, with `to`, `subject`, and `body`. Both calls use the same `INFRAI_API_KEY` and the same `https://api.infrai.cc/v1` base URL. Infrai is useful here because one key covers both parts of the flow, while the application keeps its business decision in ordinary Python.

## ADR: why this shape

We considered keeping password recovery inside the game service, using an auth platform such as Auth0 or Supabase, or letting the game service coordinate the password endpoint and email endpoint. The last option wins for this example: the password operation remains an auth capability, the message operation remains an email capability, and the decision about generated content stays next to the domain models.

The trade-off is explicit. The service owns a small amount of orchestration and must preserve the email returned by the message call. In exchange, the entry point is easy to run, the request models show the exact boundary, and a retry can be added at the client boundary without changing the game decision.

## Run the example

Set `INFRAI_API_KEY` and `PLAYER_EMAIL`, then run:

```sh
python3 src/password_reset_service.py
```

The expected local shape is a JSON object containing `"sent": true` and a returned `"message_id"`. The example uses the default sender and does not require a sender-domain setup.

## Verify the business rule

The focused test names its input and expected result: an empty moderation queue for `player@example.com` must produce `allowed=False` and `"moderation queue is missing"`; a complete game state must produce a message id after both calls. Run the exact check with:

```sh
PYTHONPATH=src pytest -q tests/test_password_reset_service.py
```

The tests use a local response opener, so they do not contact a service.

## Setting up for real use: Game Account Reset Flow

Quick start is above. For a real deployment you'll also need: The details below apply to Game Account Reset Flow.

**Account & key**

**Game Account Reset Flow:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Game Account Reset Flow: Email deliverability (required for real sending)**
- **Game Account Reset Flow:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **Game Account Reset Flow:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Game Account Reset Flow:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.
