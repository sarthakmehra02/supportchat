import ast
import json
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


class ProductionWebSocketRouting(unittest.TestCase):
    def test_production_websocket_origin_matches_the_backend_deployment(self):
        deployment = json.loads((ROOT / 'frontend/vercel.json').read_text(encoding='utf-8'))
        api = next(route for route in deployment['rewrites'] if route['source'] == '/api/:path*')
        origin = urlsplit(api['destination']).netloc
        main_source = ast.parse((ROOT / 'backend/main.py').read_text(encoding='utf-8'))
        backend_route = next(
            node.args[0].value
            for node in ast.walk(main_source)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == 'websocket'
            and node.args
        )
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn(f'wss://{origin}{backend_route}', readme)


if __name__ == '__main__':
    unittest.main()
