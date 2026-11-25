import os
import unittest
from unittest.mock import patch

from backend.config import Settings
from backend.services.redis_service import SessionStateStore


class OptionalUpstashSettings(unittest.TestCase):
    def test_optional_upstash_settings_enable_store_without_network_io(self):
        with patch.dict(os.environ, {
            'UPSTASH_REDIS_URL': 'https://e2e_test_redis.invalid',
            'UPSTASH_REDIS_TOKEN': 'e2e_test_redis_key',
        }):
            configured = Settings(_env_file=None)
        self.assertNotIn('e2e_test_redis_key', str(configured.UPSTASH_REDIS_TOKEN))
        with patch('backend.services.redis_service.settings', configured):
            self.assertTrue(SessionStateStore().use_upstash)
        with patch('backend.services.redis_service.settings', Settings(_env_file=None)):
            self.assertFalse(SessionStateStore().use_upstash)


if __name__ == '__main__':
    unittest.main()
