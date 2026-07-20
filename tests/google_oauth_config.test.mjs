import test from 'node:test';
import assert from 'node:assert/strict';


test('loads Google OAuth client configuration from environment variables', async () => {
  process.env.GOOGLE_OAUTH_CLIENT_ID = 'test-client-id';
  process.env.GOOGLE_OAUTH_CLIENT_SECRET = 'test-client-secret';

  const { OAUTH_CONFIG } = await import(
    `../antigravity-proxy/src/constants.js?oauth-env=${Date.now()}`
  );

  assert.equal(OAUTH_CONFIG.clientId, 'test-client-id');
  assert.equal(OAUTH_CONFIG.clientSecret, 'test-client-secret');
});
