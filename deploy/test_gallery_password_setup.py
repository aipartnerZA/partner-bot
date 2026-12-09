"""Loopback integration tests; production credentials are never loaded."""
import hashlib
import http.client
import importlib.util
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

spec = importlib.util.spec_from_file_location('gallery_setup', Path(__file__).with_name('gallery-password-setup.py'))
assert spec is not None and spec.loader is not None
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class GalleryPasswordSetupTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.auth = Path(self.temp.name) / 'access.htpasswd'
        # Correct record shape, but never a real/current credential.
        self.original = b'wes:$2y$10$' + b'.' * 53 + b'\n'
        self.auth.write_bytes(self.original)
        self.addCleanup(patch.stopall)
        patch.object(setup, 'AUTH', self.auth).start()
        self.reset_key = secrets.token_hex(24)
        self.server = setup.SetupServer(('127.0.0.1', 0), hashlib.sha256(self.reset_key.encode()).hexdigest(),
                                        hashlib.sha256(self.original).hexdigest(), int(time.time()) + 60)
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.addCleanup(self.close_server)

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.worker.join()

    def request(self, method='GET', key=None, *, origin=None, valid_password=True):
        host, port = self.server.server_address
        connection = http.client.HTTPConnection(str(host), int(port), timeout=5)
        try:
            headers = {}
            body = None
            if method == 'POST':
                value = secrets.token_hex(20) if valid_password else 'short'
                body = urlencode({'token': key, 'password': value, 'confirm': value})
                headers = {'Origin': origin or setup.ORIGIN, 'Content-Type': 'application/x-www-form-urlencoded'}
            connection.request(method, setup.PATH, body, headers)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def test_existing_credential_preserved_until_single_use_reset(self):
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.request('POST', self.reset_key, origin='https://example.invalid')[0], 403)
        self.assertEqual(self.request('POST', '0' * 48)[0], 404)
        self.assertEqual(self.request('POST', self.reset_key, valid_password=False)[0], 400)
        self.assertEqual(self.auth.read_bytes(), self.original)
        self.assertEqual(self.request('POST', self.reset_key)[0], 200)
        self.assertRegex(self.auth.read_bytes(), rb'^wes:\$2[aby]\$10\$[./A-Za-z0-9]{53}\n$')
        self.assertNotEqual(self.auth.read_bytes(), self.original)
        self.assertEqual(self.auth.stat().st_mode & 0o777, 0o600)
        self.assertTrue(self.server.completed)
        self.assertEqual(self.request('POST', self.reset_key)[0], 404)

    def test_expiration_leaves_existing_credential_unchanged(self):
        self.server.expires_at = int(time.time()) - 1
        self.assertEqual(self.request()[0], 404)
        self.assertEqual(self.request('POST', self.reset_key)[0], 404)
        self.assertEqual(self.auth.read_bytes(), self.original)

    def test_an_intervening_credential_change_invalidates_the_link(self):
        updated = b'wes:$2y$10$' + b'/' * 53 + b'\n'
        self.auth.write_bytes(updated)
        self.assertEqual(self.request('POST', self.reset_key)[0], 404)
        self.assertEqual(self.auth.read_bytes(), updated)

    def test_pending_enrollment_still_works(self):
        self.auth.write_bytes(setup.PENDING)
        self.server.expected_auth = hashlib.sha256(setup.PENDING).hexdigest()
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.request('POST', self.reset_key)[0], 200)
        self.assertTrue(self.server.completed)


if __name__ == '__main__':
    unittest.main()
