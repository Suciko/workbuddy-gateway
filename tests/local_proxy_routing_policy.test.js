const test = require('node:test');
const assert = require('node:assert/strict');
const { selectIncomingKey } = require('../local_proxy_routing_policy');

test('uses the key selected by NewAPI instead of a previous lease', () => {
  const leaseLocks = new Map([['sakura', { key: 'ck_old', expiresAt: 9_999 }]]);
  const selectedKey = selectIncomingKey({ apiKey: 'ck_new', leaseLocks, leaseId: 'sakura', now: 1_000 });
  assert.equal(selectedKey, 'ck_new');
  assert.deepEqual(leaseLocks.get('sakura'), { key: 'ck_new', expiresAt: 601_000 });
});

test('removes expired leases without changing the incoming key', () => {
  const leaseLocks = new Map([['expired-user', { key: 'ck_expired', expiresAt: 1_000 }]]);
  const selectedKey = selectIncomingKey({ apiKey: 'ck_selected', leaseLocks, leaseId: null, now: 1_000 });
  assert.equal(selectedKey, 'ck_selected');
  assert.equal(leaseLocks.has('expired-user'), false);
});
