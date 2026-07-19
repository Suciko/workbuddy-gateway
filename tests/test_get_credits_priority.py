import os
import sqlite3
import tempfile
import unittest

import get_credits


class GetCreditsPriorityTests(unittest.TestCase):
    def test_xianyu_is_a_lower_priority_fallback(self):
        rows = [
            (1, "Tencent-CodeBuddy-1", "ck_official", 1),
            (13, "Xianyu-Buddy-5200", "buddy_sk_fallback", 1),
        ]

        priorities = get_credits.build_priority_updates(
            rows,
            channel_expirations={1: 1000},
            channel_credits_left={1: 100.0},
        )

        self.assertEqual(priorities[1], 100)
        self.assertEqual(priorities[13], 80)
        self.assertLess(priorities[13], priorities[1])

    def test_priority_refresh_updates_xianyu_channel_and_abilities(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        db_path = handle.name
        try:
            connection = sqlite3.connect(db_path)
            connection.executescript(
                """
                CREATE TABLE channels (
                    id INTEGER PRIMARY KEY,
                    name TEXT,
                    key TEXT,
                    status INTEGER,
                    models TEXT,
                    "group" TEXT,
                    priority INTEGER,
                    weight INTEGER
                );
                CREATE TABLE abilities (
                    "group" TEXT,
                    model TEXT,
                    channel_id INTEGER,
                    enabled INTEGER,
                    priority INTEGER,
                    weight INTEGER,
                    UNIQUE("group", model, channel_id)
                );
                INSERT INTO channels VALUES (
                    13, 'Xianyu-Buddy-5200', 'buddy_sk_fallback', 1,
                    'glm-5.2,deepseek-v4-flash', 'default', 120, 100
                );
                INSERT INTO abilities VALUES (
                    'default', 'glm-5.2', 13, 1, 120, 100
                );
                """
            )
            connection.commit()
            connection.close()

            rows = [(13, "Xianyu-Buddy-5200", "buddy_sk_fallback", 1)]
            get_credits.apply_priority_updates(db_path, rows, {13: 80})

            connection = sqlite3.connect(db_path)
            channel = connection.execute(
                "SELECT priority, weight FROM channels WHERE id = 13"
            ).fetchone()
            abilities = connection.execute(
                "SELECT model, priority, weight FROM abilities "
                "WHERE channel_id = 13 ORDER BY model"
            ).fetchall()
            connection.close()

            self.assertEqual(channel, (80, 1))
            self.assertEqual(
                abilities,
                [
                    ("deepseek-v4-flash", 80, 1),
                    ("glm-5.2", 80, 1),
                ],
            )
        finally:
            os.unlink(db_path)


if __name__ == "__main__":
    unittest.main()
