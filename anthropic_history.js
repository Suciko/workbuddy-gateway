function buildAssistantHistoryMessage(contentBlocks) {
  const textParts = [];
  const reasoningParts = [];
  const toolCalls = [];

  for (const block of contentBlocks || []) {
    if (!block || typeof block !== 'object') continue;

    if (block.type === 'thinking' && typeof block.thinking === 'string') {
      reasoningParts.push(block.thinking);
    } else if (block.type === 'text') {
      textParts.push(block.text || '');
    } else if (block.type === 'tool_use') {
      toolCalls.push({
        id: block.id,
        type: 'function',
        function: {
          name: block.name,
          arguments: typeof block.input === 'string'
            ? block.input
            : JSON.stringify(block.input || {}),
        },
      });
    }
  }

  const message = {
    role: 'assistant',
    content: textParts.length > 0 ? textParts.join('\n') : null,
  };

  if (toolCalls.length > 0) {
    message.tool_calls = toolCalls;
    if (reasoningParts.length > 0) {
      message.reasoning_content = reasoningParts.join('\n');
    }
  }

  return message;
}

function buildThinkingBlockStart(index) {
  return {
    type: 'content_block_start',
    index,
    content_block: {
      type: 'thinking',
      thinking: '',
      signature: '',
    },
  };
}

function transformAssistantHistoryMessage(message, content) {
  const transformed = {
    role: 'assistant',
    content: content || null,
  };
  if (Array.isArray(message.tool_calls) && message.tool_calls.length > 0) {
    transformed.tool_calls = message.tool_calls;
  }
  if (typeof message.reasoning_content === 'string' && message.reasoning_content.length > 0) {
    transformed.reasoning_content = message.reasoning_content;
  }
  return transformed;
}

function mergeAssistantHistoryMessages(target, source) {
  const targetContent = target.content || '';
  const sourceContent = source.content || '';
  target.content = targetContent && sourceContent
    ? `${targetContent}\n\n${sourceContent}`
    : (targetContent || sourceContent || null);

  if (Array.isArray(source.tool_calls) && source.tool_calls.length > 0) {
    target.tool_calls = (target.tool_calls || []).concat(source.tool_calls);
  }

  if (source.reasoning_content) {
    target.reasoning_content = target.reasoning_content
      ? `${target.reasoning_content}\n${source.reasoning_content}`
      : source.reasoning_content;
  }
  return target;
}

function createToolCallSentinelFilter() {
  let pending = '';
  let toolCallSeen = false;
  return {
    pushContent(text) {
      if (!text) return '';
      if (text.trim().toLowerCase() === 'call') {
        pending += text;
        return '';
      }
      const visible = pending + text;
      pending = '';
      return visible;
    },
    noteToolCall() {
      toolCallSeen = true;
      pending = '';
    },
    flush() {
      const visible = toolCallSeen ? '' : pending;
      pending = '';
      return visible;
    },
  };
}

module.exports = {
  buildAssistantHistoryMessage,
  buildThinkingBlockStart,
  transformAssistantHistoryMessage,
  mergeAssistantHistoryMessages,
  createToolCallSentinelFilter,
};
