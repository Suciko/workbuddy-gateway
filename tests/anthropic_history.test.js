const test = require('node:test');
const assert = require('node:assert/strict');

const {
  buildAssistantHistoryMessage,
  buildThinkingBlockStart,
  transformAssistantHistoryMessage,
  mergeAssistantHistoryMessages,
  createToolCallSentinelFilter,
} = require('../anthropic_history');

test('preserves Claude Code thinking in an assistant tool-call history turn', () => {
  const result = buildAssistantHistoryMessage([
    { type: 'thinking', thinking: 'I should inspect the repository first.' },
    { type: 'text', text: 'I will inspect the repository.' },
    {
      type: 'tool_use',
      id: 'toolu_1',
      name: 'bash',
      input: { command: 'rg --files' },
    },
  ]);

  assert.deepEqual(result, {
    role: 'assistant',
    content: 'I will inspect the repository.',
    reasoning_content: 'I should inspect the repository first.',
    tool_calls: [{
      id: 'toolu_1',
      type: 'function',
      function: {
        name: 'bash',
        arguments: '{"command":"rg --files"}',
      },
    }],
  });
});

test('does not replay thinking for an assistant turn without a tool call', () => {
  const result = buildAssistantHistoryMessage([
    { type: 'thinking', thinking: 'This is not required next turn.' },
    { type: 'text', text: 'Final answer.' },
  ]);

  assert.deepEqual(result, {
    role: 'assistant',
    content: 'Final answer.',
  });
});

test('starts a CodeBuddy thinking stream with the complete Anthropic block shape', () => {
  assert.deepEqual(buildThinkingBlockStart(3), {
    type: 'content_block_start',
    index: 3,
    content_block: {
      type: 'thinking',
      thinking: '',
      signature: '',
    },
  });
});

test('preserves reasoning while assistant tool-call history is normalized and merged', () => {
  const first = transformAssistantHistoryMessage({
    role: 'assistant',
    content: null,
    reasoning_content: 'inspect first',
    tool_calls: [{ id: 'call_1' }],
  }, '');
  const second = transformAssistantHistoryMessage({
    role: 'assistant',
    content: null,
    reasoning_content: 'then edit',
    tool_calls: [{ id: 'call_2' }],
  }, '');

  mergeAssistantHistoryMessages(first, second);

  assert.equal(first.reasoning_content, 'inspect first\nthen edit');
  assert.deepEqual(first.tool_calls, [{ id: 'call_1' }, { id: 'call_2' }]);
});

test('suppresses the CodeBuddy call sentinel only when a tool call follows', () => {
  const filter = createToolCallSentinelFilter();

  assert.equal(filter.pushContent('call'), '');
  filter.noteToolCall();
  assert.equal(filter.flush(), '');

  const plainTextFilter = createToolCallSentinelFilter();
  assert.equal(plainTextFilter.pushContent('call'), '');
  assert.equal(plainTextFilter.flush(), 'call');
});
