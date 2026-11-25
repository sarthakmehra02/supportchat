import unittest
from unittest.mock import patch

from e2e_test_backend import app
from backend.config import settings
from fastapi.testclient import TestClient


class DevelopmentAuth(unittest.TestCase):
    def test_local_login_requires_password_and_mints_verified_role(self):
        client = TestClient(app, client=('127.0.0.1', 1234))
        credentials = {'email': 'e2e_test_invalid@example.invalid', 'password': 'e2e_test_wrong'}
        with patch.object(settings, 'ALLOW_DEV_AUTH', True), patch.object(settings, 'SUPABASE_URL', ''), \
             patch.object(settings, 'DEV_AUTH_PASSWORD', 'e2e_test_local_only_password'):
            self.assertEqual(client.get('/api/admin/agents', headers={'Authorization': 'Bearer dev_token_admin'}).status_code, 401)
            credentials['email'] = 'admin@example.com'
            self.assertEqual(client.post('/api/auth/login', json=credentials).status_code, 401)
            credentials['password'] = 'e2e_test_local_only_password'
            response = client.post('/api/auth/login', json=credentials)
            self.assertEqual(response.status_code, 200)
            token = response.json()['token']
            self.assertEqual(client.get('/api/admin/agents', headers={'Authorization': f'Bearer {token}'}).status_code, 200)
            with patch.object(settings, 'SUPABASE_URL', 'https://e2e_test_project.invalid'):
                self.assertEqual(client.post('/api/auth/login', json=credentials).status_code, 403)
                self.assertEqual(client.get('/api/admin/agents', headers={'Authorization': f'Bearer {token}'}).status_code, 401)


if __name__ == '__main__':
    unittest.main()
