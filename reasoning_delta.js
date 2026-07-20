'use strict';

const REASONING_FIELDS = ['reasoning_content', 'reasoning', 'thinking'];

function extractThinkingValue(value) {
  if (typeof value === 'string') return value;
  if (!value || typeof value !== 'object') return '';
  if (typeof value.text === 'string') return value.text;
  if (typeof value.thinking === 'string') return value.thinking;
  return '';
}

function extractReasoningDelta(delta) {
  if (!delta || typeof delta !== 'object') return '';
  if (typeof delta.reasoning_content === 'string' && delta.reasoning_content) {
    return delta.reasoning_content;
  }
  if (typeof delta.reasoning === 'string' && delta.reasoning) {
    return delta.reasoning;
  }
  return extractThinkingValue(delta.thinking);
}

function normalizeReasoningDelta(delta) {
  if (!delta || typeof delta !== 'object') return delta;
  const reasoning = extractReasoningDelta(delta);
  if (reasoning && !delta.reasoning_content) {
    delta.reasoning_content = reasoning;
  }
  delete delta.reasoning;
  delete delta.thinking;
  return delta;
}

function listReasoningFields(delta) {
  if (!delta || typeof delta !== 'object') return [];
  return REASONING_FIELDS.filter((field) => delta[field] !== undefined);
}

module.exports = {
  extractReasoningDelta,
  normalizeReasoningDelta,
  listReasoningFields,
};
