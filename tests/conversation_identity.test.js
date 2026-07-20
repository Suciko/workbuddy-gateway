const assert = require('assert');
const { getSessionCacheKey } = require('../conversation_identity');

assert.equal(
  getSessionCacheKey('key', 'model', { metadata: { session_id: 'conversation-a' } }),
  'key_model_conversation-a'
);
assert.equal(
  getSessionCacheKey('key', 'model', { metadata: { user_id: JSON.stringify({ session_id: 'conversation-b' }) } }),
  'key_model_conversation-b'
);
assert.equal(
  getSessionCacheKey('key', 'model', { metadata: { user_id: 'person-only' } }),
  null
);
console.log('conversation identity tests passed');
