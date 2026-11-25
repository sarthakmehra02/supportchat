import unittest

from backend.config import Settings


class NoUnusedDirectDatabaseUrl(unittest.TestCase):
    def test_direct_database_url_is_not_a_backend_setting(self):
        self.assertNotIn('DATABASE_URL', Settings.model_fields)


if __name__ == '__main__':
    unittest.main()
