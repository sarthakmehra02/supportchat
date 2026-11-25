import unittest
from pathlib import Path


class NoUnusedViteApiUrl(unittest.TestCase):
    def test_frontend_example_does_not_advertise_an_unused_api_url(self):
        root = Path(__file__).resolve().parents[1]
        example = (root / 'frontend/.env.example').read_text(encoding='utf-8')
        self.assertNotIn('VITE_API_URL=', example)


if __name__ == '__main__':
    unittest.main()
