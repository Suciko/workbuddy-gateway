'use strict';

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

class KeyQuarantineStore {
  constructor(filePath) {
    this.filePath = filePath;
    this.entries = {};
    try {
      const parsed = JSON.parse(fs.readFileSync(filePath, 'utf8'));
      if (parsed && typeof parsed.entries === 'object' && parsed.entries) this.entries = parsed.entries;
    } catch (_) {}
    this.clearExpired();
  }

  fingerprint(key) {
    return crypto.createHash('sha256').update(String(key)).digest('hex');
  }

  persist() {
    fs.mkdirSync(path.dirname(this.filePath), { recursive: true });
    const temporaryPath = `${this.filePath}.tmp`;
    fs.writeFileSync(temporaryPath, JSON.stringify({ version: 1, entries: this.entries }, null, 2), 'utf8');
    fs.renameSync(temporaryPath, this.filePath);
  }

  clearExpired(now = Date.now()) {
    let changed = false;
    for (const [fingerprint, entry] of Object.entries(this.entries)) {
      if (!entry || Number(entry.expiresAt) <= now) {
        delete this.entries[fingerprint];
        changed = true;
      }
    }
    if (changed) this.persist();
    return changed;
  }

  get(key, now = Date.now()) {
    this.clearExpired(now);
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
    }
  }
}

module.exports = { KeyQuarantineStore };
