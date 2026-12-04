# A monthly cap for field-service photo review

Run the local decision first:

```bash
python3 -m src.fieldservice_spend
```

It prints an accepted decision for work order `WO-1042`, with three photos, `onsite` dispatch, technician follow-up, and a projected monthly spend of `180.0` under a `200.0` cap. The deterministic boundary test rejects the same workflow when projected spend is `201.0`.

## The decision record

The incumbent is billing alerts plus a manual shutoff. This example puts the ceiling in the request path that would start photo review. A work order carries a typed id, photo count, dispatch status, follow-up flag, and projected monthly spend. The service rejects the request before an AI call when the cap is crossed.

The choice is `account.budget.set` with `hard_cap_usd` and `period`. It is explicit, lives on the account control plane, and can be read with `account.budget.get`. A retry of the write carries a client idempotency key.

Infrai uses one key and one base URL for this account control and the OpenAI-compatible call. `INFRAI_API_KEY` is read from the environment; the key is never placed in source. The AI client uses `base_url="https://api.infrai.cc/v1"` and model `auto`, so the same credential makes the call being capped.

## Files and boundary

`src/fieldservice_spend.py` contains the typed request models, the business decision, envelope-first HTTP handling, 429 backoff, budget calls, AI client setup, and webhook signature verification. The webhook helper uses the registered secret to verify one delivery body. No photo bytes are stored by this example.

The thin client decodes `{ok, data, error, metadata}` before interpreting the HTTP status. An ordinary API rejection becomes `InfraiError`, while transport and server responses remain transport errors for the caller to handle.

## Verify locally

```bash
python3 -m pytest -q tests/test_fieldservice_spend.py
```

The test input is a typed `WorkOrderRequest` at `201.0` projected monthly spend against a `200.0` hard cap. Expected result: `accepted` is `False` and the reason is `monthly hard cap reached before photo review`.

For a live account, export `INFRAI_API_KEY`, then call `InfraiClient().set_monthly_cap(200.0)` before sending eligible work orders through the decision. Keep the returned plain key from any key-creation flow in a secret store; it is shown once and cannot be retrieved a second time.

## Architecture choice

Options considered:

- Alerts plus an operator shutoff: visible after usage and dependent on a person.
- A local counter: useful for a dry run, but it cannot enforce the account ceiling shared by other callers.
- The account hard cap: the account enforces the limit, while the same key authorizes the AI request. This is the selected option.

The gotcha is privacy: photo review should receive the smallest prompt needed for the decision. Keep patient or site identifiers out of the prompt and keep the typed work-order record at the service boundary.

## Before you deploy: Fieldservice Monthly Spend Cap

Above is the happy path. The production checklist: The details below apply to Fieldservice Monthly Spend Cap.

**Account & key**

**Fieldservice Monthly Spend Cap:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.
