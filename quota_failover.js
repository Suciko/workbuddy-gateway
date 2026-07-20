'use strict';

const QUOTA_MESSAGE_PATTERN =
  /额度(?:已)?用尽|额度不足|quota\s*(?:is\s*)?(?:exhausted|used\s*up)|credits?\s*(?:are\s*)?(?:exhausted|used\s*up)/i;
const DEFAULT_QUARANTINE_MS = 5 * 60 * 1000;
const DEFAULT_LEASE_MS = 10 * 60 * 1000;
const AUTH_FAILURE_PATTERN = /\b(inactive|expired|revoked|invalid\s*(?:credential|token|api\s*key)|token\s*invalid)\b/i;

function isQuotaExhaustionResponse(statusCode, errorText) {
  const codeNum = Number(statusCode);
  const text = String(errorText || '');
  try {
    const parsed = JSON.parse(text);
    const code = parsed?.error?.data?.code ?? parsed?.error?.code ?? parsed?.code;
    if (Number(code) === 14018) return true;
  } catch (_) {
    // Some upstreams return plain text instead of JSON.
  }

  // A transport-level 429/401/403 does not identify the cause. Only rotate a
  // credential when the provider explicitly reports exhausted quota; ordinary
  // rate limits must remain on the current key and be handled by the caller.
  return codeNum === 429 && QUOTA_MESSAGE_PATTERN.test(text);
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

function isAuthenticationFailureResponse(statusCode, errorText) {
  const codeNum = Number(statusCode);
  return (codeNum === 401 || codeNum === 403) && AUTH_FAILURE_PATTERN.test(String(errorText || ''));
}

function releaseLeasesForKey(leaseLocks, key) {
  for (const [id, lease] of leaseLocks.entries()) {
    if (lease.key === key) leaseLocks.delete(id);
  }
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
  const isQuota = isQuotaExhaustionResponse(statusCode, errorText);

  if (!isQuota) {
    return { retry: false };
  }

  releaseLeasesForKey(leaseLocks, currentKey);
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
  isAuthenticationFailureResponse,
  releaseLeasesForKey,
  resolveQuotaExhaustion,
};
