/* Behavioural tests for the P1/P2 JS fixes. Run: node test_p1.js */
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');

const { prunePayloadToByteLimit, CODEBUDDY_CONTEXT_SAFETY_LIMIT } = require('../context_pruning');
const { KeyQuarantineStore } = require('../key_quarantine_store');

let pass = 0, fail = 0;
function test(name, fn) {
  try { fn(); console.log(`  ✓ ${name}`); pass++; }
  catch (e) { console.log(`  ✗ ${name}\n      ${e.message}`); fail++; }
}
const bytes = (o) => Buffer.byteLength(JSON.stringify(o), 'utf8');
const big = (n) => 'x'.repeat(n);
const LIMIT = CODEBUDDY_CONTEXT_SAFETY_LIMIT;

console.log('\n--- context_pruning: the P1-8 empty-messages bug ---');

test('BUG CASE 1: huge multimodal (array content) newest turn, no system msg -> not empty', () => {
  const payload = { model: 'm', messages: [
    { role: 'user', content: 'old' },
    { role: 'assistant', content: 'older reply' },
    { role: 'user', content: [ { type: 'text', text: 'look at this' },
      { type: 'image_url', image_url: { url: 'data:image/png;base64,' + big(950 * 1024) } } ] },
  ]};
  const out = prunePayloadToByteLimit(payload);
  assert.ok(out.pruned, 'should report pruned');
  assert.ok(out.payload.messages.length > 0, 'messages must NOT be empty');
  assert.ok(bytes(out.payload) < LIMIT, `must be under limit, got ${bytes(out.payload)}`);
});

test('BUG CASE 2: huge tool_call group as newest turn, no system msg -> not empty', () => {
  const payload = { model: 'm', messages: [
    { role: 'user', content: 'hi' },
    { role: 'assistant', content: null, tool_calls: [{ id: 't1', type: 'function', function: { name: 'read', arguments: '{}' } }] },
    { role: 'tool', tool_call_id: 't1', content: big(950 * 1024) },
  ]};
  const out = prunePayloadToByteLimit(payload);
  assert.ok(out.payload.messages.length > 0, 'messages must NOT be empty');
  assert.ok(bytes(out.payload) < LIMIT, `must be under limit, got ${bytes(out.payload)}`);
});

test('BUG CASE 3: system + huge multimodal -> keeps a user turn, not system-only', () => {
  const payload = { model: 'm', messages: [
    { role: 'system', content: 'You are helpful.' },
    { role: 'user', content: [ { type: 'text', text: 'my real question' },
      { type: 'image_url', image_url: { url: 'data:image/png;base64,' + big(950 * 1024) } } ] },
  ]};
  const out = prunePayloadToByteLimit(payload);
  const roles = out.payload.messages.map(m => m.role);
  assert.ok(roles.includes('user'), `must keep a user turn, got roles=${JSON.stringify(roles)}`);
  assert.ok(bytes(out.payload) < LIMIT);
});

test('no orphan tool message left as first kept message', () => {
  const payload = { model: 'm', messages: [
    { role: 'user', content: 'hi' },
    { role: 'assistant', content: null, tool_calls: [{ id: 't1', type: 'function', function: { name: 'r', arguments: '{}' } }] },
    { role: 'tool', tool_call_id: 't1', content: big(950 * 1024) },
  ]};
  const out = prunePayloadToByteLimit(payload);
  assert.notStrictEqual(out.payload.messages[0].role, 'tool', 'a lone tool message would trigger upstream 400');
});

test('under-limit payload is returned untouched (pruned=false)', () => {
  const payload = { model: 'm', messages: [{ role: 'user', content: 'short' }] };
  const out = prunePayloadToByteLimit(payload);
  assert.strictEqual(out.pruned, false);
  assert.deepStrictEqual(out.payload.messages, payload.messages);
});

test('normal oversized history: drops old turns, keeps newest, stays under limit', () => {
  const messages = [{ role: 'system', content: 'sys' }];
  for (let i = 0; i < 12; i++) {
    messages.push({ role: 'user', content: big(80 * 1024) });
    messages.push({ role: 'assistant', content: big(20 * 1024) });
  }
  messages.push({ role: 'user', content: 'FINAL QUESTION' });
  const out = prunePayloadToByteLimit({ model: 'm', messages });
  assert.ok(out.pruned);
  assert.ok(bytes(out.payload) < LIMIT, `got ${bytes(out.payload)}`);
  const last = out.payload.messages[out.payload.messages.length - 1];
  assert.strictEqual(last.content, 'FINAL QUESTION', 'newest turn must survive');
  assert.strictEqual(out.payload.messages[0].role, 'system', 'system prompt preserved');
});

console.log('\n--- key_quarantine_store: P1-10 IO behaviour ---');

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'kq-'));
const storePath = path.join(tmp, 'logs', 'q.json');

test('set/get roundtrip works', () => {
  const s = new KeyQuarantineStore(storePath);
  const until = Date.now() + 60000;
  s.set('ck_abc', until, 'quota_exhausted');
  assert.strictEqual(s.get('ck_abc'), until);
  assert.strictEqual(s.get('ck_other'), 0);
});

test('set persists to disk immediately (survives reload)', () => {
  const until = Date.now() + 60000;
  new KeyQuarantineStore(storePath).set('ck_persist', until, 'auth_inactive');
  assert.strictEqual(new KeyQuarantineStore(storePath).get('ck_persist'), until);
});

test('expired entries are dropped on read', () => {
  const s = new KeyQuarantineStore(storePath);
  s.set('ck_exp', Date.now() - 1000, 'quota_exhausted');
  assert.strictEqual(s.get('ck_exp'), 0);
});

test('REGRESSION: get() does NOT write to disk on the hot path', () => {
  const s = new KeyQuarantineStore(storePath);
  s.set('ck_live', Date.now() + 60000, 'x');
  s.set('ck_dead', Date.now() - 1000, 'x');       // expired -> read will prune it
  const before = fs.statSync(storePath).mtimeMs;
  const writeSpy = fs.writeFileSync;
  let writes = 0;
  fs.writeFileSync = function (...a) { writes++; return writeSpy.apply(fs, a); };
  try { for (let i = 0; i < 50; i++) s.get('ck_live'); } finally { fs.writeFileSync = writeSpy; }
  assert.strictEqual(writes, 0, `get() performed ${writes} synchronous disk writes`);
  assert.strictEqual(fs.statSync(storePath).mtimeMs, before, 'file must be untouched by reads');
});

test('REGRESSION: get() does not throw when the disk is unwritable', () => {
  const s = new KeyQuarantineStore(storePath);
  s.set('ck_live2', Date.now() + 60000, 'x');
  s.set('ck_dead2', Date.now() - 1000, 'x');
  const writeSpy = fs.writeFileSync;
  fs.writeFileSync = () => { const e = new Error('ENOSPC: no space left on device'); e.code = 'ENOSPC'; throw e; };
  try {
    assert.doesNotThrow(() => s.get('ck_live2'), 'a read must never throw on disk failure');
    assert.doesNotThrow(() => s.set('ck_x', Date.now() + 1000, 'x'), 'set must swallow disk errors too');
  } finally { fs.writeFileSync = writeSpy; }
});

test('corrupt store file does not crash construction', () => {
  const bad = path.join(tmp, 'bad.json');
  fs.writeFileSync(bad, '{ not json');
  assert.doesNotThrow(() => new KeyQuarantineStore(bad).get('anything'));
});

console.log('\n--- SSE [DONE] sentinel semantics (P1-6 logic) ---');
const isDone = (line) => line.trim() === 'data: [DONE]';
test('real sentinel terminates', () => assert.ok(isDone('data: [DONE]')));
test('sentinel with trailing whitespace terminates', () => assert.ok(isDone('data: [DONE]  ')));
test('REGRESSION: content containing [DONE] does NOT terminate', () => {
  assert.ok(!isDone('data: {"choices":[{"delta":{"content":"print(\\"[DONE]\\")"}}]}'));
  assert.ok(!isDone('data: {"choices":[{"delta":{"content":"build [DONE] ok"}}]}'));
});

console.log(`\n${pass} passed, ${fail} failed\n`);
process.exit(fail ? 1 : 0);
