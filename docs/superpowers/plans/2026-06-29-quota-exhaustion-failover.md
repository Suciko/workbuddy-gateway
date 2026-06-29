# Quota Exhaustion Failover Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make a request that receives Tencent quota error `14018` immediately release its bad lease, select the next available account, and retry within the same client request.

**Architecture:** Put quota classification and lease/candidate decisions in a small CommonJS helper so they can be tested without starting the proxy. Keep HTTP streaming in `local_proxy.js`; before response headers are written, it uses the helper to decide whether to recursively issue one new upstream attempt with the unchanged base payload.

**Tech Stack:** Node.js 18+ CommonJS, built-in `node:test`, native `https.request`, Docker Compose.

---

### Task 1: Quota failover decision helper

**Files:**
- Create: `quota_failover.js`
- Create: `tests/quota_failover.test.js`

- [ ] **Step 1: Write failing classification tests**

```js
const test = require('node:test');
const assert = require('node:assert/strict');
const {
  isQuotaExhaustionResponse,
  resolveQuotaExhaustion,
} = require('../quota_failover');

test('recognizes Tencent 14018 as quota exhaustion', () => {
  const body = JSON.stringify({ error: { data: { code: 14018, msg: '额度已用尽' } } });
  assert.equal(isQuotaExhaustionResponse(429, body), true);
});

test('does not rotate on an ordinary 429', () => {
  assert.equal(isQuotaExhaustionResponse(429, '{"error":{"message":"rate limited"}}'), false);
});
```

- [ ] **Step 2: Run the test and verify RED**

Run: `node --test tests/quota_failover.test.js`

Expected: FAIL because `../quota_failover` does not exist.

- [ ] **Step 3: Implement quota classification**

```js
const QUOTA_MESSAGE_PATTERN = /额度(?:已)?用尽|额度不足|quota\s*(?:is\s*)?(?:exhausted|used\s*up)|credits?\s*(?:are\s*)?(?:exhausted|used\s*up)/i;

function isQuotaExhaustionResponse(statusCode, errorText) {
  if (Number(statusCode) !== 429) return false;
  const text = String(errorText || '');
  try {
    const parsed = JSON.parse(text);
    const code = parsed?.error?.data?.code ?? parsed?.error?.code ?? parsed?.code;
    if (Number(code) === 14018) return true;
  } catch (_) {}
  return QUOTA_MESSAGE_PATTERN.test(text);
}
```

- [ ] **Step 4: Add failing lease and candidate tests**

```js
test('clears all leases for the exhausted key and chooses the highest eligible channel', () => {
  const badKey = 'ck_bad';
  const leases = new Map([
    ['sakura', { key: badKey, expiresAt: 99_999 }],
    ['other-bad', { key: badKey, expiresAt: 99_999 }],
    ['busy', { key: 'ck_busy', expiresAt: 99_999 }],
  ]);
  const exhausted = new Map();
  const attempted = new Set([badKey]);
  const channels = [
    { name: 'zero', key: 'ck_zero', priority: 0 },
    { name: 'busy', key: 'ck_busy', priority: 100 },
    { name: 'next', key: 'ck_next', priority: 90 },
  ];

  const result = resolveQuotaExhaustion({
    statusCode: 429,
    errorText: JSON.stringify({ error: { data: { code: 14018 } } }),
    currentKey: badKey,
    channels,
    leaseLocks: leases,
    exhaustedKeys: exhausted,
    attemptedKeys: attempted,
    leaseId: 'sakura',
    now: 1_000,
  });

  assert.equal(result.retry, true);
  assert.equal(result.nextKey, 'ck_next');
  assert.equal(leases.has('other-bad'), false);
  assert.equal(leases.get('sakura').key, 'ck_next');
  assert.equal(exhausted.has(badKey), true);
});

test('does not retry a key twice and stops when the pool is exhausted', () => {
  const result = resolveQuotaExhaustion({
    statusCode: 429,
    errorText: '额度已用尽',
    currentKey: 'ck_bad',
    channels: [{ name: 'bad', key: 'ck_bad', priority: 100 }],
    leaseLocks: new Map(),
    exhaustedKeys: new Map(),
    attemptedKeys: new Set(['ck_bad']),
    leaseId: 'sakura',
    now: 1_000,
  });
  assert.equal(result.retry, false);
  assert.equal(result.quotaExhausted, true);
});
```

- [ ] **Step 5: Run the tests and verify the new tests fail**

Run: `node --test tests/quota_failover.test.js`

Expected: classification tests PASS; routing tests FAIL because `resolveQuotaExhaustion` is missing.

- [ ] **Step 6: Implement lease cleanup and candidate selection**

```js
const DEFAULT_QUARANTINE_MS = 5 * 60 * 1000;
const DEFAULT_LEASE_MS = 10 * 60 * 1000;

function isLeasedToOther(leaseLocks, key, leaseId, now) {
  for (const [id, lease] of leaseLocks.entries()) {
    if (lease.expiresAt <= now) leaseLocks.delete(id);
    else if (id !== leaseId && lease.key === key) return true;
  }
  return false;
}

function resolveQuotaExhaustion(args) {
  if (!isQuotaExhaustionResponse(args.statusCode, args.errorText)) return { retry: false };
  const quarantineMs = args.quarantineMs ?? DEFAULT_QUARANTINE_MS;
  const leaseMs = args.leaseMs ?? DEFAULT_LEASE_MS;
  for (const [id, lease] of args.leaseLocks.entries()) {
    if (lease.key === args.currentKey) args.leaseLocks.delete(id);
  }
  args.exhaustedKeys.set(args.currentKey, args.now + quarantineMs);
  const candidates = [...args.channels]
    .filter((channel) => Number(channel.priority) > 0)
    .filter((channel) => channel.key && !args.attemptedKeys.has(channel.key))
    .filter((channel) => {
      const until = args.exhaustedKeys.get(channel.key) || 0;
      if (until <= args.now) args.exhaustedKeys.delete(channel.key);
      return until <= args.now;
    })
    .filter((channel) => !isLeasedToOther(args.leaseLocks, channel.key, args.leaseId, args.now))
    .sort((a, b) => Number(b.priority) - Number(a.priority));
  const next = candidates[0];
  if (!next) return { retry: false, quotaExhausted: true };
  if (args.leaseId) {
    args.leaseLocks.set(args.leaseId, { key: next.key, expiresAt: args.now + leaseMs });
  }
  return { retry: true, quotaExhausted: true, nextKey: next.key, channelName: next.name };
}
```

- [ ] **Step 7: Run the helper tests and verify GREEN**

Run: `node --test tests/quota_failover.test.js`

Expected: all tests PASS with no warnings.

- [ ] **Step 8: Commit isolated new files**

Run: `git add quota_failover.js tests/quota_failover.test.js && git commit -m "feat: add quota failover routing helper"`

Expected: only the two new files are committed.

### Task 2: Integrate same-request retry into the proxy

**Files:**
- Modify: `local_proxy.js:1-40`
- Modify: `local_proxy.js:1873-1960`
- Modify: `local_proxy.js:2376-3072`

- [ ] **Step 1: Import the helper and add the quarantine map**

```js
const { resolveQuotaExhaustion } = require('./quota_failover');
const exhaustedKeys = new Map();
```

- [ ] **Step 2: Preserve the request lease identity outside initial allocation**

Before the lease block, add `let requestLeaseId = null;`. After deriving the existing `leaseId`, set `requestLeaseId = leaseId;` so the response handler can replace the lease.

- [ ] **Step 3: Wrap upstream creation in a per-key attempt function**

Use this structure around the existing native HTTPS request code:

```js
const baseTencentPayload = JSON.parse(JSON.stringify(tencentPayload));
const attemptedKeys = new Set();

function sendUpstream(activeApiKey) {
  apiKey = activeApiKey;
  attemptedKeys.add(activeApiKey);
  const attemptPayload = JSON.parse(JSON.stringify(baseTencentPayload));
  // Build target URL, authorization and buddy_sk_ model mapping from activeApiKey.
  // Keep the existing 200 response streaming/non-streaming handler unchanged.
```

For `buddy_sk_`, map `attemptPayload.model`; never mutate `baseTencentPayload`. Write `attemptPayload` to the native request.

- [ ] **Step 4: Add the quota-only retry branch before writing response headers**

```js
const decision = resolveQuotaExhaustion({
  statusCode: tencentRes.statusCode,
  errorText,
  currentKey: activeApiKey,
  channels: cachedChannels,
  leaseLocks,
  exhaustedKeys,
  attemptedKeys,
  leaseId: requestLeaseId,
  now: Date.now(),
});
if (decision.retry && !res.headersSent) {
  console.warn(`[Quota Failover] ${requestLeaseId || 'anonymous'}: exhausted key ${activeApiKey.substring(0, 12)}... -> ${decision.channelName}`);
  sendUpstream(decision.nextKey);
  return;
}
```

If `decision.retry` is false, preserve the current status/body response. Close the function after `tencentReq.end()` and start it once with `sendUpstream(apiKey)`.

- [ ] **Step 5: Verify syntax and regression tests**

Run: `node --check local_proxy.js`

Expected: exit 0, no output.

Run: `node --test tests/quota_failover.test.js`

Expected: all tests PASS.

- [ ] **Step 6: Inspect the focused diff**

Run: `git diff --check -- local_proxy.js quota_failover.js tests/quota_failover.test.js`

Expected: no whitespace errors. Do not stage the already-modified `local_proxy.js`; it contains pre-existing user work outside this fix.

### Task 3: Deploy and verify the live failover

**Files:**
- Deploy: `local_proxy.js`
- Deploy: `quota_failover.js`
- Modify: `docker-compose.yml`

- [ ] **Step 1: Upload both runtime files**

Run: `scp -i C:/Users/Sakura/.ssh/id_ed25519 local_proxy.js quota_failover.js root@59.110.165.151:/root/codebuddy2api/`

Expected: both uploads exit 0.

- [ ] **Step 2: Persistently mount the helper and recreate only the proxy**

Add `./quota_failover.js:/app/quota_failover.js` beside the existing `local_proxy.js` bind mount in the cloud `docker-compose.yml`.

Run: `ssh -i C:/Users/Sakura/.ssh/id_ed25519 root@59.110.165.151 "cd /root/codebuddy2api && docker compose config -q && docker compose up -d --no-deps local_proxy"`

Expected: `codebuddy2api-local_proxy-1` is recreated successfully and both runtime files remain bind-mounted across future recreations.

- [ ] **Step 3: Verify process health and module loading**

Run: `ssh -i C:/Users/Sakura/.ssh/id_ed25519 root@59.110.165.151 "docker exec codebuddy2api-local_proxy-1 node --check /app/local_proxy.js && docker exec codebuddy2api-local_proxy-1 node -e \"require('/app/quota_failover')\" && curl -fsS http://127.0.0.1:8000/v1/models -H 'Authorization: Bearer healthcheck' >/dev/null"`

Expected: exit 0 and the container remains `Up`.

- [ ] **Step 4: Reproduce the original quota path**

Issue one controlled `glm-5.2` request through the Suciko token. Inspect logs for one sequence containing `[Tencent API Error] Status: 429` with code `14018`, then `[Quota Failover]`, followed by a successful 200 for the same client request.

- [ ] **Step 5: Verify no ten-minute bad lease remains**

Run a second controlled request immediately. It must use the replacement lease and must not route to the quarantined key. If no account is available, it may return the final 429 only after each eligible key has been attempted once.
