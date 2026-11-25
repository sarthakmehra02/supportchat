import unittest
from unittest.mock import MagicMock, patch

from e2e_test_backend import app, db_manager
from fastapi.testclient import TestClient


class Readiness(unittest.TestCase):
    def test_liveness_stays_available_and_readiness_requires_supabase_data(self):
        client = TestClient(app)
        self.assertEqual(client.get('/').status_code, 200)
        self.assertEqual(client.get('/ready').status_code, 503)

        backend = MagicMock()
        with patch.object(db_manager, 'client', backend):
            probe = backend.table.return_value.select.return_value.limit.return_value.execute
            probe.side_effect = [OSError('synthetic connection refusal'), MagicMock()]
            self.assertEqual(client.get('/ready').status_code, 503)
            self.assertEqual(client.get('/ready').status_code, 200)
            self.assertEqual(probe.call_count, 2)


if __name__ == '__main__':
    unittest.main()
