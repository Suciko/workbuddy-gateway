'use strict';

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

class KeyQuarantineStore {
  constructor(filePath) {
    this.filePath = filePath;
    this.entries = {};
    this.dirty = false;
    this.flushTimer = null;
    try {
      const parsed = JSON.parse(fs.readFileSync(filePath, 'utf8'));
      if (parsed && typeof parsed.entries === 'object' && parsed.entries) this.entries = parsed.entries;
    } catch (_) {}
    if (this.clearExpired()) this.persist();
  }

  fingerprint(key) {
    return crypto.createHash('sha256').update(String(key)).digest('hex');
  }

  // 同步落盘只在写操作（set/delete）时调用；任何磁盘错误都不向调用方抛出，
  // 避免"读一次隔离状态"因为磁盘满/只读而让整个请求失败。
  persist() {
    try {
      fs.mkdirSync(path.dirname(this.filePath), { recursive: true });
      const temporaryPath = `${this.filePath}.tmp`;
      fs.writeFileSync(temporaryPath, JSON.stringify({ version: 1, entries: this.entries }, null, 2), 'utf8');
      fs.renameSync(temporaryPath, this.filePath);
      this.dirty = false;
    } catch (error) {
      this.dirty = true;
      console.error('[KeyQuarantineStore] Failed to persist quarantine state:', error.message);
    }
  }

  // 防抖异步落盘：用于读路径上的过期清理，不阻塞事件循环。
  scheduleFlush() {
    if (this.flushTimer) return;
    this.flushTimer = setTimeout(() => {
      this.flushTimer = null;
      if (this.dirty) this.persist();
    }, 5000);
    if (typeof this.flushTimer.unref === 'function') this.flushTimer.unref();
  }

  // 只在内存中剪枝并标记 dirty；落盘交给调用方决定（写操作立即落盘，读路径防抖异步落盘）。
  clearExpired(now = Date.now()) {
    let changed = false;
    for (const [fingerprint, entry] of Object.entries(this.entries)) {
      if (!entry || Number(entry.expiresAt) <= now) {
        delete this.entries[fingerprint];
        changed = true;
      }
    }
    if (changed) this.dirty = true;
    return changed;
  }

  get(key, now = Date.now()) {
    if (this.clearExpired(now)) this.scheduleFlush();
    return Number(this.entries[this.fingerprint(key)]?.expiresAt || 0);
  }

  set(key, expiresAt, reason, now = Date.now()) {
    this.clearExpired(now);
    this.entries[this.fingerprint(key)] = { expiresAt: Number(expiresAt), reason: String(reason) };
    this.persist();
  }

  delete(key, now = Date.now()) {
    this.clearExpired(now);
    const fingerprint = this.fingerprint(key);
    if (this.entries[fingerprint]) {
      delete this.entries[fingerprint];
      this.persist();
    } else if (this.dirty) {
      this.persist();
    }
  }
}

module.exports = { KeyQuarantineStore };
