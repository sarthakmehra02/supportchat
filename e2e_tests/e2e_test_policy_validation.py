import unittest
from unittest.mock import patch

from e2e_test_backend import app, db_manager
from backend.auth.deps import get_current_user
from fastapi.testclient import TestClient


class PolicyValidation(unittest.TestCase):
    def test_rejects_invalid_thresholds_before_writing_and_keeps_aliases(self):
        app.dependency_overrides[get_current_user] = lambda: {'id': 'e2e_test_admin', 'role': 'admin'}
        self.addCleanup(app.dependency_overrides.clear)
        client = TestClient(app)
        with patch.object(db_manager, 'set_policy') as save:
            for key, value in [('max_refund_days', []), ('max_refund_days', True), ('max_refund_days', 0),
                               ('auto_reject_min_fraud_score', 101), ('max_refund_amount', -1), ('eligible_defects', {})]:
                with self.subTest(key=key, value=value):
                    self.assertEqual(client.put(f'/api/admin/policies/{key}', json={'key': key, 'value': value}).status_code, 422)
            save.assert_not_called()
            path = '/api/admin/policies/max_refund_days'
            self.assertEqual(client.put(path, json={'key': 'max_refund_days', 'value': 14}).status_code, 200)
            self.assertEqual([call.args[:2] for call in save.call_args_list], [('max_refund_days', 14), ('refund_window_days', 14)])


if __name__ == '__main__':
    unittest.main()
