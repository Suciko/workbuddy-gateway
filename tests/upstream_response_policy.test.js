const test = require('node:test');
const assert = require('node:assert/strict');

const {
  getUpstreamQuarantineDecision,
  shouldStartSseResponse,
  shouldQuarantineUpstreamKey,
} = require('../upstream_response_policy');

test('does not start an SSE response until the upstream accepts the request', () => {
  assert.equal(shouldStartSseResponse({ clientExpectsStream: true, statusCode: 200 }), true);
  assert.equal(shouldStartSseResponse({ clientExpectsStream: true, statusCode: 429 }), false);
  assert.equal(shouldStartSseResponse({ clientExpectsStream: false, statusCode: 200 }), false);
});

test('quarantines a key only for an explicit quota-exhaustion response', () => {
  assert.equal(
    shouldQuarantineUpstreamKey({
      statusCode: 429,
      errorText: JSON.stringify({ error: { data: { code: 14018 } } }),
      clientClosed: false,
    }),
    true,
  );
  assert.equal(
    shouldQuarantineUpstreamKey({
      statusCode: 429,
      errorText: '{"error":{"message":"rate limited"}}',
      clientClosed: false,
    }),
    false,
  );
});

test('never quarantines a key after the downstream client disconnects', () => {
  assert.equal(
    shouldQuarantineUpstreamKey({
      statusCode: 429,
      errorText: JSON.stringify({ error: { data: { code: 14018 } } }),
      clientClosed: true,
    }),
    false,
  );
  assert.equal(
    shouldQuarantineUpstreamKey({ clientClosed: true }),
    false,
  );
});

test('uses a 24-hour quarantine only for confirmed credential failures', () => {
  assert.deepEqual(
    getUpstreamQuarantineDecision({ statusCode: 401, errorText: '{"message":"inactive"}' }),
    { durationMs: 24 * 60 * 60 * 1000, reason: 'auth_inactive' },
  );
  assert.equal(
    getUpstreamQuarantineDecision({ statusCode: 403, errorText: '{"message":"content blocked"}' }),
    null,
  );
});
