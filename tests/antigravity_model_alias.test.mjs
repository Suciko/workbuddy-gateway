import test from 'node:test';
import assert from 'node:assert/strict';

import { resolveModelAlias } from '../antigravity-proxy/src/constants.js';

test('restores the thinking suffix stripped by New API for Opus', () => {
  assert.equal(
    resolveModelAlias('claude-opus-4-6'),
    'claude-opus-4-6-thinking',
  );
});

test('leaves native AntiGravity model identifiers unchanged', () => {
  assert.equal(resolveModelAlias('gemini-pro-agent'), 'gemini-pro-agent');
});
