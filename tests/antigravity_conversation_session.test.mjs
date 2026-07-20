import assert from 'node:assert/strict';
import test from 'node:test';

import {
    clearSessionStore,
    deriveConversationContext,
    deriveSessionId,
} from '../antigravity-proxy/src/cloudcode/session-manager.js';

test('uses a distinct upstream session for each explicit conversation and account', () => {
    clearSessionStore();
    const conversationA = deriveConversationContext({ metadata: { session_id: 'conversation-a' } });
    const conversationB = deriveConversationContext({ metadata: { session_id: 'conversation-b' } });

    const aOnAccountOne = deriveSessionId('one@example.test', conversationA);
    assert.equal(aOnAccountOne, deriveSessionId('one@example.test', conversationA));
    assert.notEqual(aOnAccountOne, deriveSessionId('one@example.test', conversationB));
    assert.notEqual(aOnAccountOne, deriveSessionId('two@example.test', conversationA));
});

test('does not create cross-request affinity without an explicit conversation id', () => {
    const first = deriveConversationContext({ messages: [{ role: 'user', content: 'same opening' }] });
    const second = deriveConversationContext({ messages: [{ role: 'user', content: 'same opening' }] });

    assert.equal(first.stable, false);
    assert.equal(second.stable, false);
    assert.notEqual(first.key, second.key);
});
