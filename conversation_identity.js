function explicitSessionId(request) {
  // 默认参数只挡 undefined，显式传 null 会让 request.metadata 抛 TypeError。
  const metadata = (request && request.metadata) || {};
  if (typeof metadata.session_id === 'string' && metadata.session_id.trim()) return metadata.session_id.trim();
  if (typeof metadata.conversation_id === 'string' && metadata.conversation_id.trim()) return metadata.conversation_id.trim();
  if (typeof metadata.user_id === 'string') {
    try {
      const user = JSON.parse(metadata.user_id);
      const sessionId = user?.session_id || user?.conversation_id;
      if (typeof sessionId === 'string' && sessionId.trim()) return sessionId.trim();
    } catch (_) {
      // A plain user id is not a safe conversation boundary.
    }
  }
  return null;
}

function getSessionCacheKey(apiKey, model, request) {
  const sessionId = explicitSessionId(request);
  return sessionId ? `${apiKey}_${model || 'default'}_${sessionId}` : null;
}

module.exports = { getSessionCacheKey };
