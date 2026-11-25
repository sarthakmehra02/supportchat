import unittest
from pathlib import Path


class NoUnusedFirebaseHelper(unittest.TestCase):
    def test_firebase_helper_is_removed(self):
        root = Path(__file__).resolve().parents[1]
        self.assertFalse((root / 'frontend/src/services/firebase.js').exists())


if __name__ == '__main__':
    unittest.main()
