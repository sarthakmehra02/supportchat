import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class FrontendTooling(unittest.TestCase):
    def test_frontend_exposes_real_lint_test_and_typecheck_commands(self):
        package = json.loads((ROOT / 'frontend/package.json').read_text(encoding='utf-8'))
        self.assertTrue(package['scripts'].get('lint', '').startswith('eslint '))
        self.assertIn('node --test', package['scripts'].get('test', ''))
        self.assertIn('tsc --project', package['scripts'].get('typecheck', ''))
        self.assertTrue((ROOT / 'frontend/eslint.config.js').is_file())
        self.assertTrue((ROOT / 'frontend/tsconfig.json').is_file())


if __name__ == '__main__':
    unittest.main()
