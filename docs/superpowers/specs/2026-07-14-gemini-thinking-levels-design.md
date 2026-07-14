# Gemini 3 Thinking Levels Design

## Goal

Make every public Gemini 3 and Gemini 3.5 model exposed through New API return
thinking blocks that VSCode Claude Code can display, while leaving Claude model
thinking behavior unchanged.

## Current Problem

The AntiGravity request converter enables Gemini thinking with the legacy
`thinkingBudget` field. Gemini 3 models require `thinkingLevel`, and internal
model identifiers such as `gemini-pro-agent` do not consistently express their
public thinking tier. As a result, successful requests often contain no thought
parts and Claude Code has nothing to render as thinking output.

## Design

Add one model-level resolver that returns the Gemini thinking level used by the
request converter. Matching is case-insensitive and follows these rules:

| Public tier | AntiGravity internal identifier | Thinking level |
| --- | --- | --- |
| Gemini 3.1 Pro High | `gemini-pro-agent` | `high` |
| Gemini 3.1 Pro Low | `gemini-3.1-pro-low` | `low` |
| Gemini 3.5 Flash High | `gemini-3-flash-agent` | `high` |
| Gemini 3.5 Flash Medium | `gemini-3.5-flash-low` | `medium` |
| Gemini 3.5 Flash Low | `gemini-3.5-flash-extra-low` | `low` |
| Gemini 3 Flash | `gemini-3-flash` | `high` |

The apparently mismatched Medium identifier is intentional: AntiGravity names
that internal upstream tier `gemini-3.5-flash-low`, while New API maps the
public Low tier to `gemini-3.5-flash-extra-low`.

For these Gemini models, the converted Google generation configuration must
contain:

```json
{
  "thinkingConfig": {
    "includeThoughts": true,
    "thinkingLevel": "high"
  }
}
```

The value changes to `medium` or `low` according to the table. The converter
must not send `thinkingBudget` together with `thinkingLevel` for Gemini 3+
models. Existing Claude thinking configuration remains unchanged.

## Compatibility

Gemini identifiers below version 3 keep the existing budget-based behavior so
this change does not silently alter Gemini 2.5 semantics. Unknown non-Gemini
models receive no Gemini thinking configuration.

## Testing and Deployment

Unit tests cover the resolver and the generated request configuration for every
public-to-internal model mapping. Tests also assert that Gemini 3 requests omit
`thinkingBudget` and that Claude thinking requests retain their existing
configuration.

After deploying the updated converter and constants into the running
`local_proxy` service, verify each of these public variants through the same
Anthropic streaming path used by Claude Code:

- Gemini 3.1 Pro High and Low
- Gemini 3.5 Flash High, Medium, and Low
- Gemini 3 Flash

Success means HTTP 200 plus at least one Anthropic `thinking` block or
`thinking_delta` event for a prompt that requires reasoning.
