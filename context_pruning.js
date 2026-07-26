const CODEBUDDY_CONTEXT_SAFETY_LIMIT = 900 * 1024;

function payloadBytes(payload) {
  return Buffer.byteLength(JSON.stringify(payload), 'utf8');
}

function groupToolCallTurns(messages) {
  const groups = [];
  for (let index = 0; index < messages.length; index += 1) {
    const message = messages[index];
    const group = [message];
    if (message?.role === 'assistant' && Array.isArray(message.tool_calls) && message.tool_calls.length > 0) {
      while (messages[index + 1]?.role === 'tool') {
        group.push(messages[index + 1]);
        index += 1;
      }
    }
    groups.push(group);
  }
  return groups;
}

// 将任意形态的 content（字符串 / 多模态数组）压成可截断的纯文本，
// 保证极端情况下也能造出一条"能塞进限制"的消息，而不是把 messages 裁成空数组。
function coerceContentToText(content) {
  if (typeof content === 'string') return content;
  if (Array.isArray(content)) {
    return content
      .map((block) => {
        if (!block || typeof block !== 'object') return '';
        if (typeof block.text === 'string') return block.text;
        if (block.type === 'image' || block.type === 'image_url') return '[image omitted]';
        return '';
      })
      .filter(Boolean)
      .join('\n');
  }
  return '';
}

function truncateMessageToFit(payload, prefixMessages, message, limit) {
  if (!message) return null;

  // 统一成纯文本 content 再做二分截断（兼容多模态数组）。
  const text = typeof message.content === 'string'
    ? message.content
    : coerceContentToText(message.content);
  if (!text) return null;

  // tool 角色一律降级为 user：作为唯一保留的消息时，落单的 tool 消息
  // （缺少配对的 assistant.tool_calls）会让上游直接返回 400。
  message = message.role === 'tool'
    ? { role: 'user', content: `[Tool Result of ${message.name || 'tool'}]\n${text}` }
    : { ...message, content: text, tool_calls: undefined };

  let low = 1;
  let high = message.content.length;
  let best = null;

  while (low <= high) {
    const midpoint = Math.floor((low + high) / 2);
    const candidate = { ...message, content: message.content.slice(0, midpoint) };
    const messages = [...prefixMessages, candidate];
    if (payloadBytes({ ...payload, messages }) < limit) {
      best = candidate;
      low = midpoint + 1;
    } else {
      high = midpoint - 1;
    }
  }

  return best;
}

function prunePayloadToByteLimit(payload, limit = CODEBUDDY_CONTEXT_SAFETY_LIMIT) {
  if (!payload || !Array.isArray(payload.messages) || payloadBytes(payload) < limit) {
    return { payload, pruned: false };
  }

  const firstMessage = payload.messages[0]?.role === 'system' ? payload.messages[0] : null;
  const groups = groupToolCallTurns(firstMessage ? payload.messages.slice(1) : payload.messages);
  const keptGroups = [];

  for (let index = groups.length - 1; index >= 0; index -= 1) {
    const candidateGroups = [groups[index], ...keptGroups];
    const messages = [firstMessage, ...candidateGroups.flat()].filter(Boolean);
    if (payloadBytes({ ...payload, messages }) >= limit) {
      if (keptGroups.length === 0) {
        // 最新一轮自己就超限：无论它是单条、多模态还是 tool_call 组，
        // 都必须保住一条可用消息，否则会把 messages 裁成空数组（上游直接 400）。
        const lastGroup = groups[index];
        const anchor = lastGroup[lastGroup.length - 1] || lastGroup[0];
        const truncated = truncateMessageToFit(
          payload,
          firstMessage ? [firstMessage] : [],
          anchor,
          limit,
        );
        if (truncated) keptGroups.unshift([truncated]);
      }
      break;
    }
    keptGroups.unshift(groups[index]);
  }

  let finalMessages = [firstMessage, ...keptGroups.flat()].filter(Boolean);

  // 兜底 1：绝不返回空 messages。
  if (finalMessages.length === 0) {
    const lastMessage = payload.messages[payload.messages.length - 1];
    const text = coerceContentToText(lastMessage && lastMessage.content) || '(context truncated)';
    finalMessages = [{ role: 'user', content: text.slice(0, 4000) }];
  }

  // 兜底 2：只剩一条 system 消息（用户的问题被裁没了）同样是坏请求，
  // 补一条截断后的最新用户内容回去。
  if (finalMessages.length === 1 && finalMessages[0].role === 'system') {
    const lastMessage = payload.messages[payload.messages.length - 1];
    const text = coerceContentToText(lastMessage && lastMessage.content) || '(context truncated)';
    finalMessages.push({ role: 'user', content: text.slice(0, 4000) });
  }

  return {
    payload: { ...payload, messages: finalMessages },
    pruned: true,
  };
}

module.exports = {
  CODEBUDDY_CONTEXT_SAFETY_LIMIT,
  prunePayloadToByteLimit,
};
