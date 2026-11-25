import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def values(path):
    result = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if line and not line.lstrip().startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            result[key.strip()] = value.strip()
    return result


class SafeLocalSetupTemplates(unittest.TestCase):
    def test_templates_do_not_enable_external_ai_providers_by_default(self):
        backend = values(ROOT / 'backend/.env.example')
        self.assertEqual(backend.get('NVIDIA_NIM_API_KEY'), '')
        for name in ('SIGHTENGINE_API_USER', 'SIGHTENGINE_API_SECRET',
                     'SIGHTENGINE_API_USER_2', 'SIGHTENGINE_API_SECRET_2',
                     'SIGHTENGINE_API_USER_3', 'SIGHTENGINE_API_SECRET_3'):
            self.assertEqual(backend.get(name), '')

    def test_local_env_files_are_ignored_and_frontend_has_no_server_secrets(self):
        ignore = (ROOT / '.gitignore').read_text(encoding='utf-8')
        self.assertIn('\n.env\n', ignore)
        self.assertIn('backend/.env', ignore)
        self.assertIn('frontend/.env', ignore)
        frontend = values(ROOT / 'frontend/.env.example')
        self.assertNotIn('SUPABASE_SERVICE_ROLE_KEY', frontend)
        self.assertNotIn('NVIDIA_NIM_API_KEY', frontend)


if __name__ == '__main__':
    unittest.main()
