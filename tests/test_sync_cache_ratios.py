import json
import os
import sqlite3
import tempfile
import unittest

import sync_cache_ratios


class SyncCacheRatiosTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = sqlite3.connect(self.db_path)
        conn.execute('CREATE TABLE options (key TEXT PRIMARY KEY, value TEXT)')
        conn.execute(
            'INSERT INTO options VALUES (?, ?)',
            ('CacheRatio', json.dumps({'gemini-3-flash': 0.1})),
        )
        conn.commit()
        conn.close()

    def tearDown(self):
        os.unlink(self.db_path)

    def test_merges_domestic_cache_ratios_into_effective_cache_ratio(self):
        sync_cache_ratios.apply_cache_ratios(self.db_path)

        conn = sqlite3.connect(self.db_path)
        value = conn.execute("SELECT value FROM options WHERE key = 'CacheRatio'").fetchone()[0]
        conn.close()
        ratios = json.loads(value)
        self.assertEqual(ratios['gemini-3-flash'], 0.1)
        self.assertEqual(ratios['deepseek-v4-flash'], 0.02)
        self.assertEqual(ratios['deepseek-v4-pro'], 0.0083)
        self.assertEqual(ratios['glm-5.2'], 0.1)
        self.assertEqual(ratios['x-dsv4f'], 0.02)
        self.assertEqual(ratios['x-dsv4p'], 0.0083)


if __name__ == '__main__':
    unittest.main()
