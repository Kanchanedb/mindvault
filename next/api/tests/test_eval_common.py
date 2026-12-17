import io
import json
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from app import database
from eval.common import report, temporary_library


class EvaluationTests(unittest.TestCase):
    def test_library_url_and_remote_or_overridden_targets_are_rejected_without_connecting(self):
        with patch("eval.common.psycopg.connect") as connect:
            for url in ("", "postgresql://localhost/mindvault", "postgresql://example.org/postgres",
                        "postgresql://localhost/postgres?host=example.org"):
                with self.subTest(url=url), patch.dict(os.environ, MINDVAULT_EVAL_DATABASE_URL=url):
                    with self.assertRaises(SystemExit), temporary_library():
                        self.fail("Invalid URL accepted")
            connect.assert_not_called()

    def test_temporary_database_is_dropped_even_if_setup_fails(self):
        original = database.DATABASE_URL
        with patch.dict(os.environ, {"MINDVAULT_EVAL_DATABASE_URL": "postgresql://localhost/postgres"}, clear=True), \
                patch("eval.common.psycopg.connect") as connect, \
                patch.object(database, "initialize_database", side_effect=RuntimeError("setup failed")):
            with self.assertRaisesRegex(RuntimeError, "setup failed"), temporary_library():
                self.fail("Unexpected successful setup")
            calls = connect.return_value.__enter__.return_value.execute.call_args_list
            create, drop = [call.args[0].as_string() for call in calls]
            self.assertRegex(create, r'^CREATE DATABASE "mindvault_eval_[0-9a-f]{32}"$')
            self.assertEqual(drop, create.replace("CREATE", "DROP"))
        self.assertEqual(database.DATABASE_URL, original)

    def test_regression_prints_measured_values_and_fails(self):
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(report("test", {"hits": 3}, {"hits": 2}), 1)
        output = json.loads(stream.getvalue())
        self.assertFalse(output["passed"])
        self.assertEqual(output["actual"]["hits"], 2)
