import test from 'node:test';
import assert from 'node:assert/strict';

import { getGeminiThinkingLevel } from '../antigravity-proxy/src/constants.js';
import { convertAnthropicToGoogle } from '../antigravity-proxy/src/format/request-converter.js';

function convert(model) {
  return convertAnthropicToGoogle({
    model,
    max_tokens: 4096,
    messages: [{ role: 'user', content: 'Think carefully, then answer.' }],
  });
}

test('maps Gemini 3 public and internal identifiers to thinking levels', () => {
  const cases = new Map([
    ['gemini-pro-agent', 'high'],
    ['gemini-3-flash-agent', 'high'],
    ['gemini-3.1-pro-high', 'high'],
    ['gemini-3.1-pro-low', 'low'],
    ['gemini-3.5-flash-high', 'high'],
    ['gemini-3.5-flash-medium', 'medium'],
    // AntiGravity uses this internal identifier for the public Medium tier.
    ['gemini-3.5-flash-low', 'medium'],
    ['gemini-3.5-flash-extra-low', 'low'],
    ['gemini-3-flash', 'high'],
    ['GEMINI-3.5-FLASH-MEDIUM', 'medium'],
  ]);

  for (const [model, expected] of cases) {
    assert.equal(getGeminiThinkingLevel(model), expected, model);
  }
});

test('does not assign Gemini 3 thinking levels to older or unrelated models', () => {
  for (const model of ['gemini-2.5-flash-thinking', 'claude-opus-4-6-thinking', '', null]) {
    assert.equal(getGeminiThinkingLevel(model), null, String(model));
  }
});

test('converts every deployed Gemini 3 identifier to level-based thinking config', () => {
  const cases = new Map([
    ['gemini-pro-agent', 'high'],
    ['gemini-3.1-pro-low', 'low'],
    ['gemini-3-flash-agent', 'high'],
    ['gemini-3.5-flash-low', 'medium'],
    ['gemini-3.5-flash-extra-low', 'low'],
    ['gemini-3-flash', 'high'],
  ]);

  for (const [model, thinkingLevel] of cases) {
    const thinkingConfig = convert(model).generationConfig.thinkingConfig;
    assert.deepEqual(thinkingConfig, { includeThoughts: true, thinkingLevel }, model);
    assert.equal('thinkingBudget' in thinkingConfig, false, model);
  }
});

test('keeps Gemini 2.5 explicit-thinking models on budget config', () => {
  const thinkingConfig = convert('gemini-2.5-flash-thinking').generationConfig.thinkingConfig;

  assert.equal(thinkingConfig.includeThoughts, true);
  assert.equal(typeof thinkingConfig.thinkingBudget, 'number');
  assert.equal('thinkingLevel' in thinkingConfig, false);
});

test('leaves Claude thinking configuration unchanged', () => {
  const thinkingConfig = convert('claude-opus-4-6-thinking').generationConfig.thinkingConfig;

  assert.equal(thinkingConfig.include_thoughts, true);
  assert.equal(thinkingConfig.thinking_budget, 32000);
  assert.equal('thinkingLevel' in thinkingConfig, false);
});
