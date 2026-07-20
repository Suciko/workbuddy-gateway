const test = require('node:test');
const assert = require('node:assert/strict');

const {
  extractReasoningDelta,
  normalizeReasoningDelta,
  listReasoningFields,
} = require('../reasoning_delta');

test('extracts reasoning from all known upstream delta field names', () => {
  assert.equal(extractReasoningDelta({ reasoning_content: 'a' }), 'a');
  assert.equal(extractReasoningDelta({ reasoning: 'b' }), 'b');
  assert.equal(extractReasoningDelta({ thinking: 'c' }), 'c');
  assert.equal(extractReasoningDelta({ thinking: { text: 'd' } }), 'd');
  assert.equal(extractReasoningDelta({ thinking: { thinking: 'e' } }), 'e');
});

test('prefers reasoning_content when several aliases are present', () => {
  assert.equal(
    extractReasoningDelta({ reasoning_content: 'canonical', reasoning: 'alias' }),
    'canonical',
  );
});

test('normalizes alternate reasoning fields for OpenAI-compatible clients', () => {
  const delta = { content: '', reasoning: 'hidden thought' };

  normalizeReasoningDelta(delta);

  assert.deepEqual(delta, { content: '', reasoning_content: 'hidden thought' });
});

test('lists reasoning field names without exposing their contents', () => {
  assert.deepEqual(
    listReasoningFields({ content: 'answer', reasoning: 'secret', thinking: { text: 'secret2' } }),
    ['reasoning', 'thinking'],
  );
});
