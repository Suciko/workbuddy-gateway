const test = require('node:test');
const assert = require('node:assert/strict');

const {
  isQuotaExhaustionResponse,
  isAuthenticationFailureResponse,
  releaseLeasesForKey,
  resolveQuotaExhaustion,
} = require('../quota_failover');

test('recognizes Tencent 14018 as quota exhaustion', () => {
  const body = JSON.stringify({
    error: { data: { code: 14018, msg: '额度已用尽' } },
  });

  assert.equal(isQuotaExhaustionResponse(429, body), true);
});

test('recognizes an explicit quota exhaustion message', () => {
  assert.equal(isQuotaExhaustionResponse(429, '额度已用尽，请购买加量包'), true);
});

test('does not rotate on an ordinary 429', () => {
  assert.equal(
    isQuotaExhaustionResponse(429, '{"error":{"message":"rate limited"}}'),
    false,
  );
});

test('does not rotate on a quota-looking non-429 response', () => {
  assert.equal(isQuotaExhaustionResponse(403, '额度已用尽'), false);
});

test('recognizes explicit inactive and revoked credentials', () => {
  assert.equal(isAuthenticationFailureResponse(401, '{"message":"inactive"}'), true);
  assert.equal(isAuthenticationFailureResponse(403, '{"error":{"message":"token revoked"}}'), true);
});

test('does not quarantine generic authorization responses', () => {
  assert.equal(isAuthenticationFailureResponse(401, '{"message":"bad request"}'), false);
  assert.equal(isAuthenticationFailureResponse(403, '{"message":"content blocked"}'), false);
});

test('releases every lease using a confirmed invalid credential', () => {
  const leaseLocks = new Map([
    ['sakura', { key: 'ck_bad', expiresAt: 99_999 }],
    ['other-user', { key: 'ck_bad', expiresAt: 99_999 }],
    ['healthy-user', { key: 'ck_good', expiresAt: 99_999 }],
  ]);
  releaseLeasesForKey(leaseLocks, 'ck_bad');
  assert.equal(leaseLocks.has('sakura'), false);
  assert.equal(leaseLocks.has('other-user'), false);
  assert.equal(leaseLocks.get('healthy-user').key, 'ck_good');
});

test('clears every bad lease and chooses the highest eligible channel', () => {
  const badKey = 'ck_bad';
  const leaseLocks = new Map([
    ['sakura', { key: badKey, expiresAt: 99_999 }],
    ['also-bad', { key: badKey, expiresAt: 99_999 }],
    ['busy-user', { key: 'ck_busy', expiresAt: 99_999 }],
  ]);
  const exhaustedKeys = new Map();
  const attemptedKeys = new Set([badKey]);

  const decision = resolveQuotaExhaustion({
    statusCode: 429,
    errorText: JSON.stringify({ error: { data: { code: 14018 } } }),
    currentKey: badKey,
    channels: [
      { name: 'disabled-by-priority', key: 'ck_zero', priority: 0 },
      { name: 'leased-to-someone-else', key: 'ck_busy', priority: 100 },
      { name: 'next-account', key: 'ck_next', priority: 90 },
      { name: 'lower-account', key: 'ck_lower', priority: 80 },
    ],
    leaseLocks,
    exhaustedKeys,
    attemptedKeys,
    leaseId: 'sakura',
    now: 1_000,
  });

  assert.deepEqual(decision, {
    retry: true,
    quotaExhausted: true,
    nextKey: 'ck_next',
    channelName: 'next-account',
  });
  assert.equal(leaseLocks.has('also-bad'), false);
  assert.equal(leaseLocks.get('sakura').key, 'ck_next');
  assert.equal(exhaustedKeys.get(badKey), 301_000);
});

test('skips keys already tried by the same request', () => {
  const decision = resolveQuotaExhaustion({
    statusCode: 429,
    errorText: '额度已用尽',
    currentKey: 'ck_second',
    channels: [
      { name: 'first', key: 'ck_first', priority: 100 },
      { name: 'second', key: 'ck_second', priority: 90 },
      { name: 'third', key: 'ck_third', priority: 80 },
    ],
    leaseLocks: new Map(),
    exhaustedKeys: new Map(),
    attemptedKeys: new Set(['ck_first', 'ck_second']),
    leaseId: 'sakura',
    now: 1_000,
  });

  assert.equal(decision.nextKey, 'ck_third');
});

test('stops after each eligible key has been attempted once', () => {
  const decision = resolveQuotaExhaustion({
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

  assert.deepEqual(decision, { retry: false, quotaExhausted: true });
});

test('does not mutate leases for an ordinary 429', () => {
  const leaseLocks = new Map([
    ['sakura', { key: 'ck_current', expiresAt: 99_999 }],
  ]);

  const decision = resolveQuotaExhaustion({
    statusCode: 429,
    errorText: '{"error":{"message":"rate limited"}}',
    currentKey: 'ck_current',
    channels: [{ name: 'next', key: 'ck_next', priority: 100 }],
    leaseLocks,
    exhaustedKeys: new Map(),
    attemptedKeys: new Set(['ck_current']),
    leaseId: 'sakura',
    now: 1_000,
  });

  assert.deepEqual(decision, { retry: false });
  assert.equal(leaseLocks.get('sakura').key, 'ck_current');
});
