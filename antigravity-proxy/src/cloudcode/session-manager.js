/**
 * Conversation-scoped Cloud Code session IDs.
 *
 * An upstream session must never be shared merely because two requests happen
 * to use the same Google account. We therefore scope it by account and by an
 * explicit client conversation identifier. Requests without one get a fresh
 * ephemeral context instead of a guessed, potentially shared identity.
 */

import crypto from 'crypto';

const runtimeSessionStore = new Map();

function explicitConversationId(anthropicRequest = {}) {
    const metadata = anthropicRequest.metadata || {};
    if (typeof metadata.session_id === 'string' && metadata.session_id.trim()) {
        return metadata.session_id.trim();
    }
    if (typeof metadata.conversation_id === 'string' && metadata.conversation_id.trim()) {
        return metadata.conversation_id.trim();
    }
    if (typeof metadata.user_id === 'string') {
        try {
            const user = JSON.parse(metadata.user_id);
            const id = user?.session_id || user?.conversation_id;
            if (typeof id === 'string' && id.trim()) return id.trim();
        } catch {
            // A plain user ID identifies a person, not a conversation, so do not use it.
        }
    }
    return null;
}

export function deriveConversationContext(anthropicRequest) {
    const explicitId = explicitConversationId(anthropicRequest);
    if (!explicitId) {
        return { key: `request:${crypto.randomUUID()}`, stable: false };
    }
    const digest = crypto.createHash('sha256').update(explicitId).digest('hex');
    return { key: `conversation:${digest}`, stable: true };
}

export function deriveSessionId(accountEmail, conversationContext) {
    const conversationKey = conversationContext?.key || `request:${crypto.randomUUID()}`;
    const scopeKey = `${accountEmail || 'unassigned'}:${conversationKey}`;
    if (!runtimeSessionStore.has(scopeKey)) {
        runtimeSessionStore.set(scopeKey, crypto.randomUUID() + Date.now().toString());
    }
    return runtimeSessionStore.get(scopeKey);
}

export function clearSessionStore() {
    runtimeSessionStore.clear();
}
