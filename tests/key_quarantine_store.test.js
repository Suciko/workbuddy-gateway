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

    // 读路径立即在内存里剪枝……
    assert.equal(store.get('ck_secret', now + 100), 0);
    assert.equal(Object.keys(store.entries).length, 0);

    // ……但不同步落盘：读一次隔离状态不该为了清理而阻塞在磁盘 IO 上
    // （磁盘满/只读时也不能让请求失败）。落盘由防抖定时器异步完成。
    assert.equal(Object.keys(JSON.parse(fs.readFileSync(statePath, 'utf8')).entries).length, 1);
    assert.equal(store.dirty, true);
  });
});

test('a later write operation flushes the read-path pruning to disk', () => {
  withStateFile((statePath) => {
    const now = Date.now();
    const store = new KeyQuarantineStore(statePath);
    store.set('ck_expired', now + 100, 'auth_inactive', now);

    assert.equal(store.get('ck_expired', now + 100), 0);

    // 任何写操作都会立即落盘，把读路径上攒下的剪枝一并写掉。
    store.delete('ck_absent', now + 100);

    const persisted = JSON.parse(fs.readFileSync(statePath, 'utf8'));
    assert.equal(Object.keys(persisted.entries).length, 0);
    assert.equal(store.dirty, false);
  });
});
