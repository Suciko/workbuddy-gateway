import test from 'node:test';
import assert from 'node:assert/strict';

import {
  clearExpiredOAuthFlows,
  hasActiveOAuthFlow,
} from '../antigravity-proxy/src/webui/oauth-flow-guard.js';

test('rejects a second account login while an OAuth callback is pending', () => {
  const pendingFlows = new Map([
    ['first-state', { timestamp: 10_000 }],
  ]);

  assert.equal(hasActiveOAuthFlow(pendingFlows), true);
});

test('aborts and removes expired OAuth callback listeners', () => {
  let aborted = 0;
  const pendingFlows = new Map([
    ['expired', { timestamp: 1_000, abortServer: () => { aborted += 1; } }],
    ['current', { timestamp: 9_500, abortServer: () => { aborted += 1; } }],
  ]);

  clearExpiredOAuthFlows(pendingFlows, 10_000, 5_000);

  assert.equal(aborted, 1);
  assert.deepEqual([...pendingFlows.keys()], ['current']);
});
