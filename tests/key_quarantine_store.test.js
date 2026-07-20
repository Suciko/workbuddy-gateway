const fs = require('fs');
const os = require('os');
const path = require('path');
const test = require('node:test');
const assert = require('node:assert/strict');
const { KeyQuarantineStore } = require('../key_quarantine_store');

function withStateFile(callback) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'codebuddy-quarantine-'));
  const statePath = path.join(dir, 'state.json');
  try { callback(statePath); } finally { fs.rmSync(dir, { recursive: true, force: true }); }
}

test('persists a key quarantine without storing the raw credential', () => {
  withStateFile((statePath) => {
    const now = Date.now();
    const store = new KeyQuarantineStore(statePath);
    store.set('ck_secret', now + 2_000, 'auth_inactive', now);
    assert.equal(store.get('ck_secret', now + 1_500), now + 2_000);
    assert.equal(fs.readFileSync(statePath, 'utf8').includes('ck_secret'), false);
    assert.equal(new KeyQuarantineStore(statePath).get('ck_secret', now + 1_500), now + 2_000);
  });
});

test('drops expired quarantines when they are read', () => {
  withStateFile((statePath) => {
    const now = Date.now();
    const store = new KeyQuarantineStore(statePath);
    store.set('ck_secret', now + 100, 'auth_inactive', now);
    assert.equal(store.get('ck_secret', now + 100), 0);
    assert.equal(Object.keys(JSON.parse(fs.readFileSync(statePath, 'utf8')).entries).length, 0);
  });
});
