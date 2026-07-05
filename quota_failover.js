'use strict';

const QUOTA_MESSAGE_PATTERN =
  /额度(?:已)?用尽|额度不足|quota\s*(?:is\s*)?(?:exhausted|used\s*up)|credits?\s*(?:are\s*)?(?:exhausted|used\s*up)/i;
const DEFAULT_QUARANTINE_MS = 5 * 60 * 1000;
const DEFAULT_LEASE_MS = 10 * 60 * 1000;

function isQuotaExhaustionResponse(statusCode, errorText) {
  const codeNum = Number(statusCode);
  // 429 (rate limits), 401 (unauthorized), 403 (forbidden) are all failures requiring failover
  if (codeNum === 429 || codeNum === 401 || codeNum === 403) return true;

  const text = String(errorText || '');
  try {
    const parsed = JSON.parse(text);
    const code = parsed?.error?.data?.code ?? parsed?.error?.code ?? parsed?.code;
    if (Number(code) === 14018) return true;
  } catch (_) {
    // Some upstreams return plain text instead of JSON.
  }

  return QUOTA_MESSAGE_PATTERN.test(text);
}

function isLeasedToOther(leaseLocks, key, leaseId, now) {
  for (const [id, lease] of leaseLocks.entries()) {
    if (lease.expiresAt <= now) {
      leaseLocks.delete(id);
    } else if (id !== leaseId && lease.key === key) {
      return true;
    }
  }

  return false;
}

function resolveQuotaExhaustion({
  statusCode,
  errorText,
  currentKey,
  channels,
  leaseLocks,
  exhaustedKeys,
  attemptedKeys,
  leaseId,
  now = Date.now(),
  quarantineMs = DEFAULT_QUARANTINE_MS,
  leaseMs = DEFAULT_LEASE_MS,
  isLocalUser = false,
}) {
  if (!isQuotaExhaustionResponse(statusCode, errorText)) {
    return { retry: false };
  }

  for (const [id, lease] of leaseLocks.entries()) {
    if (lease.key === currentKey) leaseLocks.delete(id);
  }
  exhaustedKeys.set(currentKey, now + quarantineMs);

  const candidates = [...channels]
    .filter((channel) => Number(channel.priority) > 0)
    .filter((channel) => channel.key && !attemptedKeys.has(channel.key))
    .filter((channel) => {
      if (isLocalUser && channel.key.startsWith('buddy_sk_')) {
        return false;
      }
      return true;
    })
    .filter((channel) => {
      const exhaustedUntil = exhaustedKeys.get(channel.key) || 0;
      if (exhaustedUntil <= now) exhaustedKeys.delete(channel.key);
      return exhaustedUntil <= now;
    })
    .filter(
      (channel) =>
        !isLeasedToOther(leaseLocks, channel.key, leaseId, now),
    )
    .sort((left, right) => Number(right.priority) - Number(left.priority));

  const nextChannel = candidates[0];
  if (!nextChannel) {
    return { retry: false, quotaExhausted: true };
  }

  if (leaseId) {
    leaseLocks.set(leaseId, {
      key: nextChannel.key,
      expiresAt: now + leaseMs,
    });
  }

  return {
    retry: true,
    quotaExhausted: true,
    nextKey: nextChannel.key,
    channelName: nextChannel.name,
  };
}

module.exports = {
  isQuotaExhaustionResponse,
  resolveQuotaExhaustion,
};
