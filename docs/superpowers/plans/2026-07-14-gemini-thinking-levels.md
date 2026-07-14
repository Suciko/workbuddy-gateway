# Gemini Thinking Levels Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make all exposed Gemini 3 and 3.5 variants emit Claude-compatible thinking output by sending the correct Google `thinkingLevel` configuration.

**Architecture:** Add a pure model-to-level resolver in `constants.js`, then let the request converter choose level-based configuration for Gemini 3+ and retain budget-based configuration for Gemini 2.5. Preserve the existing Claude path unchanged and verify behavior through unit tests plus the deployed Anthropic streaming endpoint.

**Tech Stack:** Node.js ES modules, Node built-in test runner, Docker Compose, AntiGravity Cloud Code proxy.

## Global Constraints

- High models, `gemini-pro-agent`, `gemini-3-flash-agent`, and unqualified `gemini-3-flash` use `thinkingLevel: "high"`.
- The internal `gemini-3.5-flash-low` model used by the public Medium tier uses `thinkingLevel: "medium"`.
- The internal `gemini-3.5-flash-extra-low` model used by the public Low tier uses `thinkingLevel: "low"`.
- Every Gemini 3 thinking configuration includes `includeThoughts: true` and omits `thinkingBudget`.
- Gemini 2.5 keeps budget-based thinking behavior.
- Claude thinking behavior remains unchanged.

---

### Task 1: Model-level resolver and request conversion

**Files:**
- Create: `tests/gemini_thinking_levels.test.mjs`
- Modify: `antigravity-proxy/src/constants.js`
- Modify: `antigravity-proxy/src/format/request-converter.js`

**Interfaces:**
- Produces: `getGeminiThinkingLevel(modelName: string): "high" | "medium" | "low" | null`.
- Consumes: `convertAnthropicToGoogle(anthropicRequest)` and its existing `generationConfig` output.

- [ ] **Step 1: Write failing resolver tests**

Create table-driven tests asserting the required levels for `gemini-pro-agent`, `gemini-3-flash-agent`, `gemini-3.1-pro-high`, `gemini-3.1-pro-low`, `gemini-3.5-flash-high`, `gemini-3.5-flash-medium`, `gemini-3.5-flash-low` (the deployed internal Medium tier), `gemini-3.5-flash-extra-low`, and `gemini-3-flash`. Assert `null` for Gemini 2.5 and non-Gemini models.

- [ ] **Step 2: Run tests and verify RED**

Run: `node --test tests/gemini_thinking_levels.test.mjs`

Expected: FAIL because `getGeminiThinkingLevel` is not exported.

- [ ] **Step 3: Implement the resolver**

Add a case-insensitive pure function to `constants.js`. Match the two Agent identifiers first, then `extra-low`, `medium`, `high`, and `low` suffixes for Gemini major version 3 or newer; treat exact `gemini-3-flash` as high. Update `isThinkingModel` to regard a non-null resolved level as thinking-capable while retaining explicit `-thinking` support.

- [ ] **Step 4: Write failing request-conversion tests**

For every public-to-internal mapping, call `convertAnthropicToGoogle` with a minimal user message. Assert the exact `{ includeThoughts: true, thinkingLevel }` object and absence of `thinkingBudget`. Add regression assertions that `gemini-2.5-flash-thinking` still has `thinkingBudget` and Claude thinking still has `include_thoughts` plus `thinking_budget`.

- [ ] **Step 5: Run tests and verify the new assertions fail**

Run: `node --test tests/gemini_thinking_levels.test.mjs`

Expected: resolver assertions pass, but Gemini 3 conversion assertions fail because the converter still emits `thinkingBudget`.

- [ ] **Step 6: Implement level-based conversion**

Import `getGeminiThinkingLevel` in `request-converter.js`. For a Gemini model with a resolved level, emit only `includeThoughts` and `thinkingLevel`; otherwise retain the existing clamped budget configuration for explicit Gemini 2.5 thinking models.

- [ ] **Step 7: Run focused and existing regression tests**

Run:

```powershell
node --test tests/gemini_thinking_levels.test.mjs tests/antigravity_model_alias.test.mjs
node --test tests/*.test.mjs
```

Expected: all tests pass with zero failures.

- [ ] **Step 8: Commit the implementation**

```powershell
git add tests/gemini_thinking_levels.test.mjs antigravity-proxy/src/constants.js antigravity-proxy/src/format/request-converter.js
git commit -m "fix: enable thinking levels for Gemini 3 models"
```

### Task 2: Deploy and verify the production stream

**Files:**
- Modify on server: `/root/codebuddy2api/antigravity-proxy/src/constants.js`
- Modify on server: `/root/codebuddy2api/antigravity-proxy/src/format/request-converter.js`
- Modify on server: `/root/codebuddy2api/docker-compose.yml` only if the converter is not already bind-mounted.

**Interfaces:**
- Consumes: the tested converter files from Task 1.
- Produces: Anthropic SSE `thinking` and `thinking_delta` events from `http://127.0.0.1:8002/v1/messages`.

- [ ] **Step 1: Back up the two deployed source files**

Copy each deployed file to a timestamped `.bak` sibling before replacement.

- [ ] **Step 2: Deploy the tested files and ensure bind mounts**

Upload `constants.js` and `request-converter.js`. If needed, add a read-only bind mount for the converter next to the existing AntiGravity source mounts, then recreate only `local_proxy`.

- [ ] **Step 3: Verify service health**

Run `docker compose ps local_proxy`, inspect fresh startup logs, and call `GET http://127.0.0.1:8002/health`.

Expected: service is running and health returns success.

- [ ] **Step 4: Probe every internal model through Anthropic streaming**

Send reasoning prompts to `gemini-pro-agent`, `gemini-3.1-pro-low`, `gemini-3-flash-agent`, `gemini-3.5-flash-low`, `gemini-3.5-flash-extra-low`, and `gemini-3-flash`. Record HTTP status plus counts of `thinking` and `thinking_delta` events.

Expected: every model returns HTTP 200 and at least one thinking event for a reasoning prompt.

- [ ] **Step 5: Check recent New API routing logs**

Confirm that the public models still map to their intended internal model names and that no `INVALID_ARGUMENT` response appears after deployment.

- [ ] **Step 6: Report exact verification results**

Provide the per-model status/event matrix and disclose any upstream model that returns no thought block despite receiving the verified configuration.
