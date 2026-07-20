const test = require('node:test');
const assert = require('node:assert/strict');

const {
  CODEBUDDY_CONTEXT_SAFETY_LIMIT,
  prunePayloadToByteLimit,
} = require('../context_pruning');

test('keeps CodeBuddy requests below the pre-degradation safety limit', () => {
  assert.equal(CODEBUDDY_CONTEXT_SAFETY_LIMIT, 900 * 1024);
  const payload = {
    model: 'glm-5.2',
    messages: [
      { role: 'system', content: 'system prompt' },
      ...Array.from({ length: 16 }, (_, index) => ({
        role: index % 2 === 0 ? 'user' : 'assistant',
        content: `${index}:${'x'.repeat(64 * 1024)}`,
      })),
    ],
  };

  const result = prunePayloadToByteLimit(payload);

  assert.equal(result.pruned, true);
  assert.ok(Buffer.byteLength(JSON.stringify(result.payload), 'utf8') < CODEBUDDY_CONTEXT_SAFETY_LIMIT);
  assert.deepEqual(result.payload.messages[0], payload.messages[0]);
  assert.equal(result.payload.messages.at(-1).content, payload.messages.at(-1).content);
});

test('does not split an assistant tool call from its following tool results', () => {
  const payload = {
    messages: [
      { role: 'system', content: 's' },
      { role: 'user', content: 'x'.repeat(910 * 1024) },
      { role: 'assistant', content: null, tool_calls: [{ id: 'call_1', function: { name: 'read' } }] },
      { role: 'tool', tool_call_id: 'call_1', content: 'result' },
      { role: 'assistant', content: 'done' },
    ],
  };

  const result = prunePayloadToByteLimit(payload);
  const roles = result.payload.messages.map((message) => message.role);

  assert.deepEqual(roles, ['system', 'assistant', 'tool', 'assistant']);
});

test('keeps a truncated newest message instead of dropping the user request', () => {
  const payload = {
    messages: [
      { role: 'system', content: 'system prompt' },
      { role: 'user', content: 'x'.repeat(500) },
    ],
  };

  const result = prunePayloadToByteLimit(payload, 160);

  assert.equal(result.pruned, true);
  assert.equal(result.payload.messages.at(-1).role, 'user');
  assert.ok(result.payload.messages.at(-1).content.length > 0);
  assert.ok(Buffer.byteLength(JSON.stringify(result.payload), 'utf8') < 160);
});
