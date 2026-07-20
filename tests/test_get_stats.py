import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout

import get_stats


class GetStatsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = sqlite3.connect(self.db_path)
        conn.executescript(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY, username TEXT, display_name TEXT,
                quota INTEGER, used_quota INTEGER, request_count INTEGER
            );
            CREATE TABLE channels (
                id INTEGER PRIMARY KEY, name TEXT, base_url TEXT
            );
            CREATE TABLE logs (
                user_id INTEGER, model_name TEXT, prompt_tokens INTEGER,
                completion_tokens INTEGER, quota INTEGER, use_time REAL,
                other TEXT, type INTEGER, channel_id INTEGER
            );
            INSERT INTO users VALUES (1, 'alice', 'Alice', 1000, 0, 0);
            INSERT INTO channels VALUES (1, 'Tencent-CodeBuddy-1', 'http://127.0.0.1:8000');
            INSERT INTO channels VALUES (2, 'External', 'https://example.test/v1');
            """
        )
        conn.executemany(
            "INSERT INTO logs VALUES (?, ?, ?, ?, ?, ?, ?, 2, ?)",
            [
                # 本地代理记录的是净新增输入 100，缓存读取 900，因此真实总输入为 1000。
                (1, 'deepseek-v4-flash', 100, 20, 1, 1.0,
                 json.dumps({'cache_tokens': 900, 'cache_creation_tokens': 1000}), 1),
                # 外部渠道记录的 prompt_tokens 已经是总输入，不能再加一次缓存读取。
                (1, 'external-model', 1000, 30, 2, 2.0,
                 json.dumps({'cache_tokens': 900, 'cache_creation_tokens': 0}), 2),
            ],
        )
        conn.commit()
        conn.close()

    def tearDown(self):
        os.unlink(self.db_path)

    def test_uses_channel_source_and_exposes_cache_read_write_and_net_input(self):
        result = get_stats.get_stats(self.db_path)

        global_stats = result['global']
        self.assertEqual(global_stats['input_tokens'], 2000)
        self.assertEqual(global_stats['net_input_tokens'], 200)
        self.assertEqual(global_stats['cache_read_tokens'], 1800)
        self.assertEqual(global_stats['cache_write_tokens'], 1000)
        self.assertEqual(global_stats['cache_hit_rate'], 90.0)
        self.assertEqual(result['by_model']['deepseek-v4-flash']['input_tokens'], 1000)
        self.assertEqual(result['by_model']['external-model']['input_tokens'], 1000)


if __name__ == '__main__':
    unittest.main()
