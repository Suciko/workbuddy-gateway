# Gemini 3.6 Flash Variant Registration Design

## Goal

Expose all four upstream Gemini 3.6 Flash variants through the public NewAPI model catalog while preserving the existing `gemini-3.6-flash` behavior.

## Evidence and current state

- The live Antigravity `/v1/models` response exposes `gemini-3.6-flash-high`, `gemini-3.6-flash-medium`, `gemini-3.6-flash-low`, and `gemini-3.6-flash-tiered`.
- The current public registration exposes only `gemini-3.6-flash`, mapped to `gemini-3.6-flash-tiered`.
- A live request to `gemini-3.6-flash-high` returned both a thinking block and `thinking_delta`; the tiered variant returned ordinary text without thinking events.
- The existing request and response conversion layers already support Gemini thinking configuration and `thought`-to-`thinking_delta` conversion, so this change does not modify that core path.

## Public model contract

Keep the existing alias and add explicit variants:

| Public model | Upstream model | Purpose |
| --- | --- | --- |
| `gemini-3.6-flash` | `gemini-3.6-flash-tiered` | Backward-compatible default |
| `gemini-3.6-flash-high` | `gemini-3.6-flash-high` | Explicit high-thinking variant |
| `gemini-3.6-flash-medium` | `gemini-3.6-flash-medium` | Explicit medium variant |
| `gemini-3.6-flash-low` | `gemini-3.6-flash-low` | Explicit low-cost/low variant |

The existing default alias must not be remapped to High, because doing so would silently change the behavior and cost of existing clients.

## Implementation scope

Update `setup_antigravity_channel.py` and its tests to:

1. Add the three public variant names to `PUBLIC_MODELS`.
2. Add the three one-to-one mappings to `MODEL_MAPPING`.
3. Reuse the existing internal billing ratios for all three variants: `ModelRatio=0.75`, `CompletionRatio=6.0`, and `CacheRatio=0.1`. These are gateway billing ratios, not claims about Google's official prices.
4. Add non-empty model descriptions for each variant.
5. Keep upstream model validation strict so `--check` and `--apply` fail instead of registering an unavailable upstream ID.
6. Extend metadata and model-list tests to cover twelve public models in total.

No changes are planned for the Antigravity proxy's thinking conversion code, account data, or OAuth flow.

## Deployment and verification

Before applying the channel update on the server:

1. Run the focused registration tests locally.
2. Run the script in read-only `--check` mode against the live model endpoint.
3. Back up the server's NewAPI database through the existing operational procedure.
4. Apply the idempotent channel/model registration.
5. Verify that all four public model names are listed and map to the expected upstream IDs.
6. Send a minimal request through the public gateway to confirm the High alias produces thinking events while the existing default remains available.

The deployment must not print API keys, OAuth tokens, refresh tokens, or database contents.

## Rollback

If the channel update causes a regression, restore the pre-apply NewAPI database backup or rerun the previous registration definition. The existing `gemini-3.6-flash` mapping remains unchanged, minimizing compatibility risk.

