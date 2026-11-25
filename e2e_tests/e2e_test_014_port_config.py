import unittest
from unittest.mock import patch

from backend.config import Settings
from scripts import run_dev


class DevelopmentPortConfig(unittest.TestCase):
    def test_dev_runner_uses_same_default_and_forwards_custom_port(self):
        self.assertEqual(Settings(_env_file=None).PORT, 8001)
        with patch.object(run_dev.shutil, 'which', return_value='npm'), \
             patch.object(run_dev, 'responding', side_effect=[True, False]) as probe, \
             patch.object(run_dev.subprocess, 'Popen') as launch:
            launch.return_value.poll.return_value = 0
            run_dev.main(['--backend-port', '8841'])
        self.assertEqual(probe.call_args_list[0].args[0], 'http://127.0.0.1:8841/')
        self.assertEqual(launch.call_args.kwargs['env']['CLAIMSPRO_BACKEND_URL'], 'http://127.0.0.1:8841')


if __name__ == '__main__':
    unittest.main()
