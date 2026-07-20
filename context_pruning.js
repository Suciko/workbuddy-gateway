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

function truncateMessageToFit(payload, prefixMessages, message, limit) {
  if (!message || typeof message.content !== 'string') return null;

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
      if (keptGroups.length === 0 && groups[index].length === 1) {
        const truncated = truncateMessageToFit(
          payload,
          firstMessage ? [firstMessage] : [],
          groups[index][0],
          limit,
        );
        if (truncated) keptGroups.unshift([truncated]);
      }
      break;
    }
    keptGroups.unshift(groups[index]);
  }

  return {
    payload: { ...payload, messages: [firstMessage, ...keptGroups.flat()].filter(Boolean) },
    pruned: true,
  };
}

module.exports = {
  CODEBUDDY_CONTEXT_SAFETY_LIMIT,
  prunePayloadToByteLimit,
};
