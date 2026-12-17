import tempfile
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

from app import auth
from app import main


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.password_file = root / "owner.json"
        self.session_key_file = root / "session.key"
        self.patches = [
            patch.object(auth, "AUTH_DIR", root),
            patch.object(auth, "PASSWORD_FILE", self.password_file),
            patch.object(auth, "SESSION_KEY_FILE", self.session_key_file),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temporary.cleanup()

    def test_password_is_salted_and_verified(self):
        auth.set_owner_password("my-private-mindvault-passphrase")
        self.assertTrue(auth.verify_owner_password("my-private-mindvault-passphrase"))
        self.assertFalse(auth.verify_owner_password("incorrect-passphrase"))
        self.assertEqual(self.password_file.stat().st_mode & 0o777, 0o600)

    def test_password_requires_minimum_length(self):
        with self.assertRaises(ValueError):
            auth.set_owner_password("too-short")

    def test_signed_session_expires_and_rejects_tampering(self):
        token = auth.create_session()
        issued = int(token.split(".", 1)[0])
        self.assertTrue(auth.valid_session(token, now=issued + 60))
        self.assertFalse(auth.valid_session(token + "x", now=issued + 60))
        self.assertFalse(auth.valid_session(token, now=issued + auth.SESSION_MAX_AGE + 1))

    def test_password_change_invalidates_existing_sessions(self):
        auth.set_owner_password("one-secure-test-passphrase")
        old_token = auth.create_session()
        auth.set_owner_password("another-secure-test-passphrase")
        self.assertFalse(auth.valid_session(old_token))

    def test_login_sets_secure_httponly_strict_cookie(self):
        request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))
        with patch.object(main, "password_is_configured", return_value=True), \
             patch.object(main, "verify_owner_password", return_value=True), \
             patch.object(main, "create_session", return_value="signed-session-token"):
            response = main.auth_login(request, main.LoginRequest(password="secure-test-passphrase"))
        cookie = response.headers["set-cookie"].lower()
        self.assertIn("secure", cookie)
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=strict", cookie)


if __name__ == "__main__":
    unittest.main()
