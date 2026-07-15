'use strict';

function selectIncomingKey({ apiKey, leaseLocks, leaseId, now = Date.now(), leaseMs = 10 * 60 * 1000 }) {
  for (const [id, lease] of leaseLocks.entries()) {
    if (!lease || Number(lease.expiresAt) <= now) leaseLocks.delete(id);
  }
  if (leaseId && apiKey) leaseLocks.set(leaseId, { key: apiKey, expiresAt: now + leaseMs });
  return apiKey;
}

module.exports = { selectIncomingKey };
