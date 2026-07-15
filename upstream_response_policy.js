'use strict';

const { isAuthenticationFailureResponse, isQuotaExhaustionResponse } = require('./quota_failover');

const QUOTA_QUARANTINE_MS = 5 * 60 * 1000;
const AUTH_QUARANTINE_MS = 24 * 60 * 60 * 1000;

function shouldStartSseResponse({ clientExpectsStream, statusCode }) {
  return clientExpectsStream === true && Number(statusCode) === 200;
}

function getUpstreamQuarantineDecision({ statusCode, errorText, clientClosed = false }) {
  if (clientClosed) return null;
  if (isAuthenticationFailureResponse(statusCode, errorText)) {
    return { durationMs: AUTH_QUARANTINE_MS, reason: 'auth_inactive' };
  }
  if (isQuotaExhaustionResponse(statusCode, errorText)) {
    return { durationMs: QUOTA_QUARANTINE_MS, reason: 'quota_exhausted' };
  }
  return null;
}

function shouldQuarantineUpstreamKey(options) {
  return getUpstreamQuarantineDecision(options) !== null;
}

module.exports = {
  AUTH_QUARANTINE_MS,
  QUOTA_QUARANTINE_MS,
  getUpstreamQuarantineDecision,
  shouldStartSseResponse,
  shouldQuarantineUpstreamKey,
};
