import json
import unittest
from unittest.mock import patch

import httpx
from e2e_test_backend import app  # Activates the external-network guard.
from backend.config import settings
from backend.services.llm_service import llm_service


class NIMFallback(unittest.TestCase):
    def test_transient_failure_uses_fallback_but_401_and_429_do_not_retry(self):
        for status in (503, 401, 429):
            models = []

            def fake_nim(request):
                model = json.loads(request.content)['model']
                models.append(model)
                if model == 'e2e_test_primary':
                    return httpx.Response(status, json={})
                return httpx.Response(200, json={'choices': [{'message': {'content': 'e2e_test_reply'}}]})

            adapter = httpx.Client(transport=httpx.MockTransport(fake_nim))
            with self.subTest(status=status), patch.object(settings, 'NVIDIA_NIM_API_KEY', 'nvapi-e2e_test_never_sent'), \
                 patch.object(settings, 'LLM_MODEL', 'e2e_test_primary'), patch.object(settings, 'LLM_FALLBACK_MODEL', 'e2e_test_fallback'), \
                 patch('httpx.Client', return_value=adapter):
                reply = llm_service._call_nim([{'role': 'user', 'content': 'e2e_test_question'}])
                self.assertEqual(models, ['e2e_test_primary', 'e2e_test_fallback'] if status == 503 else ['e2e_test_primary'])
                self.assertEqual(reply, 'e2e_test_reply' if status == 503 else None)


if __name__ == '__main__':
    unittest.main()
