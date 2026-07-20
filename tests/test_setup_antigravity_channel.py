import json
import io
import os
import sqlite3
import tempfile
import threading
import unittest
from unittest import mock
from contextlib import closing
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import setup_antigravity_channel as setup


class AntigravityConfigurationTests(unittest.TestCase):
    def setUp(self):
        handle, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        self.addCleanup(lambda: os.path.exists(self.db_path) and os.remove(self.db_path))
        self._create_database()

    def _create_database(self):
        conn = sqlite3.connect(self.db_path)
        conn.executescript(
            """
            CREATE TABLE channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type INTEGER, key TEXT, status INTEGER, name TEXT,
                weight INTEGER, created_time INTEGER, base_url TEXT,
                models TEXT, [group] TEXT, model_mapping TEXT,
                priority INTEGER, auto_ban INTEGER
            );
            CREATE TABLE abilities (
                [group] TEXT, model TEXT, channel_id INTEGER,
                enabled INTEGER, priority INTEGER, weight INTEGER, tag TEXT,
                UNIQUE([group], model, channel_id)
            );
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT, role INTEGER, [group] TEXT, status INTEGER
            );
            CREATE TABLE tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER, name TEXT, status INTEGER,
                [group] TEXT, cross_group_retry INTEGER
            );
            CREATE TABLE vendors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE, description TEXT, icon TEXT,
                status INTEGER, created_time INTEGER, updated_time INTEGER
            );
            CREATE TABLE models (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                model_name TEXT UNIQUE, description TEXT, icon TEXT, tags TEXT,
                vendor_id INTEGER, endpoints TEXT, status INTEGER,
                sync_official INTEGER, created_time INTEGER,
                updated_time INTEGER, deleted_at TEXT, name_rule INTEGER
            );
            CREATE TABLE options (key TEXT PRIMARY KEY, value TEXT);

            INSERT INTO channels
                (type, key, status, name, weight, created_time, base_url,
                 models, [group], model_mapping, priority, auto_ban)
            VALUES
                (1, 'domestic-key', 1, 'Domestic', 1, 1,
                 'http://127.0.0.1:8000', 'domestic-model', 'default', '', 0, 0);
            INSERT INTO abilities
                ([group], model, channel_id, enabled, priority, weight, tag)
            VALUES ('default', 'domestic-model', 1, 1, 0, 1, '');

            INSERT INTO users (id, username, role, [group], status) VALUES
                (1, 'root-admin', 100, 'default', 1),
                (2, 'normal-admin', 10, 'default', 1),
                (3, 'ordinary-user', 1, 'default', 1);
            INSERT INTO tokens (id, user_id, name, status, [group], cross_group_retry) VALUES
                (1, 1, 'root-default', 1, 'default', 0),
                (2, 1, 'root-vip', 1, 'vip', 0),
                (3, 2, 'admin-blank', 1, '', 0),
                (4, 3, 'ordinary-default', 1, 'default', 0);

            INSERT INTO options (key, value) VALUES
                ('ModelRatio', '{"domestic-model":0.5}'),
                ('CompletionRatio', '{"domestic-model":2.0}'),
                ('CacheRatio', '{"domestic-model":0.25}'),
                ('GroupRatio', '{"default":1.0,"vip":1.0}');
            """
        )
        conn.commit()
        conn.close()

    def _available_upstream_models(self):
        return set(setup.MODEL_MAPPING.values())

    def _start_models_server(self):
        expected = self._available_upstream_models()

        class ModelsHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = json.dumps({"data": [{"id": model} for model in sorted(expected)]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, _format, *_args):
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), ModelsHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def test_exposes_exactly_eight_public_model_aliases(self):
        expected = (
            "claude-opus-4-6-thinking",
            "claude-sonnet-4-6",
            "gemini-3.1-pro-high",
            "gemini-3.1-pro-low",
            "gemini-3.5-flash-high",
            "gemini-3.5-flash-medium",
            "gemini-3.5-flash-low",
            "gemini-3-flash",
        )

        self.assertEqual(getattr(setup, "PUBLIC_MODELS", None), expected)

    def test_rejects_an_incomplete_upstream_model_list(self):
        validator = getattr(setup, "validate_upstream_models", lambda _models: None)

        with self.assertRaisesRegex(ValueError, "missing upstream models"):
            validator({"claude-opus-4-6-thinking"})

    def test_fetches_model_ids_from_the_antigravity_models_endpoint(self):
        expected = self._available_upstream_models()
        server = self._start_models_server()

        fetcher = getattr(setup, "fetch_available_models", lambda _url: set())
        actual = fetcher(f"http://127.0.0.1:{server.server_port}/v1/models")

        self.assertEqual(actual, expected)

    def test_cli_check_mode_is_read_only_and_outputs_json(self):
        server = self._start_models_server()
        output = io.StringIO()
        main = getattr(setup, "main", lambda _args=None: -1)

        with redirect_stdout(output):
            exit_code = main([
                "--check",
                "--db",
                self.db_path,
                "--models-url",
                f"http://127.0.0.1:{server.server_port}/v1/models",
            ])

        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(output.getvalue())["mode"], "check")
        with closing(sqlite3.connect(self.db_path)) as conn:
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM channels WHERE name = 'Antigravity-Proxy'"
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                json.loads(
                    conn.execute(
                        "SELECT value FROM options WHERE key = 'ModelRatio'"
                    ).fetchone()[0]
                ),
                {"domestic-model": 0.5},
            )
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM sqlite_master "
                    "WHERE type = 'trigger' AND name LIKE 'trg_antigravity_%'"
                ).fetchone()[0],
                0,
            )

    def test_check_mode_reports_ready_without_writing_the_database(self):
        runner = getattr(setup, "run_configuration", lambda *_args, **_kwargs: None)

        result = runner(
            self.db_path,
            self._available_upstream_models(),
            apply=False,
        )

        self.assertEqual(result, {"mode": "check", "ready": True, "model_count": 8})
        with closing(sqlite3.connect(self.db_path)) as conn:
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM channels WHERE name = 'Antigravity-Proxy'"
                ).fetchone()[0],
                0,
            )

    def test_configures_exactly_eight_public_channel_models_and_abilities(self):
        apply_configuration = getattr(setup, "apply_configuration", lambda *_args: None)

        self.assertEqual(
            setup.MODEL_MAPPING["gemini-3.1-pro-high"],
            "gemini-pro-agent",
        )

        apply_configuration(self.db_path, self._available_upstream_models())

        with closing(sqlite3.connect(self.db_path)) as conn:
            channel = conn.execute(
                "SELECT id, type, models, model_mapping, [group] FROM channels WHERE name = ?",
                ("Antigravity-Proxy",),
            ).fetchone()
            self.assertIsNotNone(channel)
            channel_id, channel_type, models, mapping, group_name = channel
            self.assertEqual(channel_type, 14)
            self.assertEqual(tuple(models.split(",")), setup.PUBLIC_MODELS)
            self.assertEqual(json.loads(mapping), setup.MODEL_MAPPING)
            self.assertEqual(group_name, "admin")

            abilities = conn.execute(
                "SELECT model, [group], enabled, weight FROM abilities "
                "WHERE channel_id = ? ORDER BY model",
                (channel_id,),
            ).fetchall()
            self.assertEqual([row[0] for row in abilities], sorted(setup.PUBLIC_MODELS))
            self.assertTrue(all(row[1:] == ("admin", 1, 1) for row in abilities))
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM abilities WHERE model = 'domestic-model'"
                ).fetchone()[0],
                1,
            )

    def test_merges_official_prices_without_changing_domestic_prices(self):
        setup.apply_configuration(self.db_path, self._available_upstream_models())

        with closing(sqlite3.connect(self.db_path)) as conn:
            options = {
                key: json.loads(value)
                for key, value in conn.execute(
                    "SELECT key, value FROM options WHERE key IN "
                    "('ModelRatio','CompletionRatio','CacheRatio',"
                    "'billing_setting.billing_mode','billing_setting.billing_expr')"
                )
            }

        self.assertEqual(options["ModelRatio"]["domestic-model"], 0.5)
        self.assertEqual(options["CompletionRatio"]["domestic-model"], 2.0)
        self.assertEqual(options["CacheRatio"]["domestic-model"], 0.25)

        expected_model_ratios = {
            "claude-opus-4-6-thinking": 2.5,
            "claude-sonnet-4-6": 1.5,
            "gemini-3.1-pro-high": 1.0,
            "gemini-3.1-pro-low": 1.0,
            "gemini-3.5-flash-high": 0.75,
            "gemini-3.5-flash-medium": 0.75,
            "gemini-3.5-flash-low": 0.75,
            "gemini-3-flash": 0.25,
        }
        for model, ratio in expected_model_ratios.items():
            self.assertEqual(options["ModelRatio"].get(model), ratio)
            self.assertEqual(options["CompletionRatio"].get(model), 5.0 if model.startswith("claude-") else 6.0)
            self.assertEqual(options["CacheRatio"].get(model), 0.1)

        for model in ("gemini-3.1-pro-high", "gemini-3.1-pro-low"):
            self.assertEqual(options.get("billing_setting.billing_mode", {}).get(model), "tiered_expr")
            expression = options.get("billing_setting.billing_expr", {}).get(model, "")
            self.assertIn("len <= 200000", expression)
            self.assertIn('tier("standard"', expression)
            self.assertIn('tier("long_context"', expression)
            self.assertIn("p * 4", expression)
            self.assertIn("c * 18", expression)

    def test_registers_metadata_for_only_the_eight_public_models(self):
        setup.apply_configuration(self.db_path, self._available_upstream_models())

        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT m.model_name, m.description, v.name, m.endpoints, m.status "
                "FROM models m JOIN vendors v ON v.id = m.vendor_id "
                "ORDER BY m.model_name"
            ).fetchall()

        self.assertEqual([row[0] for row in rows], sorted(setup.PUBLIC_MODELS))
        for model, description, vendor, endpoints, status in rows:
            self.assertTrue(description)
            self.assertEqual(vendor, "Anthropic" if model.startswith("claude-") else "Google")
            self.assertEqual(set(json.loads(endpoints)), {"openai", "anthropic"})
            self.assertEqual(status, 1)

    def test_role_driven_admin_access_and_auto_tokens_are_automatic(self):
        setup.apply_configuration(self.db_path, self._available_upstream_models())

        with closing(sqlite3.connect(self.db_path)) as conn:
            users = dict(conn.execute("SELECT id, [group] FROM users"))
            tokens = dict(conn.execute("SELECT id, [group] FROM tokens"))
            options = dict(
                conn.execute(
                    "SELECT key, value FROM options WHERE key IN "
                    "('UserUsableGroups','AutoGroups','DefaultUseAutoGroup','GroupRatio')"
                )
            )

            self.assertEqual(users, {1: "admin", 2: "admin", 3: "default"})
            self.assertEqual(tokens, {1: "auto", 2: "vip", 3: "auto", 4: "default"})

            usable_groups = json.loads(options.get("UserUsableGroups", "{}"))
            self.assertIn("auto", usable_groups)
            self.assertNotIn("admin", usable_groups)
            self.assertEqual(set(json.loads(options.get("AutoGroups", "[]"))), {"default", "admin"})
            self.assertEqual(options.get("DefaultUseAutoGroup"), "true")
            self.assertEqual(json.loads(options["GroupRatio"])["admin"], 1.0)

            conn.execute(
                "INSERT INTO users (id, username, role, [group], status) "
                "VALUES (4, 'future-user', 1, 'default', 1)"
            )
            conn.execute(
                "INSERT INTO tokens (id, user_id, name, status, [group], cross_group_retry) "
                "VALUES (5, 4, 'future-token', 1, 'default', 0)"
            )
            conn.execute("UPDATE users SET role = 10 WHERE id = 4")
            conn.commit()
            setup.sync_admin_access(self.db_path)
            self.assertEqual(
                conn.execute("SELECT [group] FROM users WHERE id = 4").fetchone()[0],
                "admin",
            )
            self.assertEqual(
                conn.execute("SELECT [group] FROM tokens WHERE id = 5").fetchone()[0],
                "auto",
            )

            conn.execute("UPDATE users SET role = 1 WHERE id = 4")
            conn.commit()
            setup.sync_admin_access(self.db_path)
            self.assertEqual(
                conn.execute("SELECT [group] FROM users WHERE id = 4").fetchone()[0],
                "default",
            )
            conn.execute("UPDATE users SET [group] = 'admin' WHERE id = 4")
            conn.commit()
            setup.sync_admin_access(self.db_path)
            self.assertEqual(
                conn.execute("SELECT [group] FROM users WHERE id = 4").fetchone()[0],
                "default",
            )

            conn.execute(
                "INSERT INTO users (id, username, role, [group], status) "
                "VALUES (5, 'future-admin', 10, 'default', 1)"
            )
            conn.commit()
            setup.sync_admin_access(self.db_path)
            self.assertEqual(
                conn.execute("SELECT [group] FROM users WHERE id = 5").fetchone()[0],
                "admin",
            )
            conn.execute(
                "INSERT INTO tokens (id, user_id, name, status, [group], cross_group_retry) "
                "VALUES (6, 5, 'new-admin-token', 1, 'default', 0)"
            )
            conn.commit()
            setup.sync_admin_access(self.db_path)
            self.assertEqual(
                conn.execute("SELECT [group] FROM tokens WHERE id = 6").fetchone()[0],
                "auto",
            )

    def test_rolls_back_every_change_when_admin_configuration_fails(self):
        with mock.patch.object(
            setup, "_configure_admin_access", side_effect=RuntimeError("boom")
        ):
            with self.assertRaises(RuntimeError):
                setup.apply_configuration(self.db_path, self._available_upstream_models())

        with closing(sqlite3.connect(self.db_path)) as conn:
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM channels WHERE name = 'Antigravity-Proxy'"
                ).fetchone()[0],
                0,
            )

    def test_configuration_does_not_break_new_api_table_rebuilds(self):
        setup.apply_configuration(self.db_path, self._available_upstream_models())

        with closing(sqlite3.connect(self.db_path)) as conn:
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM sqlite_master "
                    "WHERE type = 'trigger' AND name LIKE 'trg_antigravity_%'"
                ).fetchone()[0],
                0,
            )
            conn.execute("ALTER TABLE users RENAME TO users__old")
            conn.execute(
                "CREATE TABLE users ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, "
                "role INTEGER, [group] TEXT, status INTEGER)"
            )
            conn.execute("INSERT INTO users SELECT * FROM users__old")
            conn.execute("DROP TABLE users__old")
            conn.commit()

    def test_repeated_apply_does_not_create_duplicate_records(self):
        setup.apply_configuration(self.db_path, self._available_upstream_models())
        setup.apply_configuration(self.db_path, self._available_upstream_models())

        with closing(sqlite3.connect(self.db_path)) as conn:
            channel_id = conn.execute(
                "SELECT id FROM channels WHERE name = 'Antigravity-Proxy'"
            ).fetchone()[0]
            counts = {
                "channels": conn.execute(
                    "SELECT COUNT(*) FROM channels WHERE name = 'Antigravity-Proxy'"
                ).fetchone()[0],
                "abilities": conn.execute(
                    "SELECT COUNT(*) FROM abilities WHERE channel_id = ?",
                    (channel_id,),
                ).fetchone()[0],
                "models": conn.execute(
                    "SELECT COUNT(*) FROM models WHERE model_name IN "
                    "(" + ",".join("?" for _ in setup.PUBLIC_MODELS) + ")",
                    setup.PUBLIC_MODELS,
                ).fetchone()[0],
                "vendors": conn.execute(
                    "SELECT COUNT(*) FROM vendors WHERE name IN ('Anthropic','Google')"
                ).fetchone()[0],
                "triggers": conn.execute(
                    "SELECT COUNT(*) FROM sqlite_master "
                    "WHERE type = 'trigger' AND name LIKE 'trg_antigravity_%'"
                ).fetchone()[0],
            }

        self.assertEqual(
            counts,
            {"channels": 1, "abilities": 8, "models": 8, "vendors": 2, "triggers": 0},
        )


if __name__ == "__main__":
    unittest.main()
