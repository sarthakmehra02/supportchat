"""Read-only reachability probe for the user-confirmed Supabase hostname."""
import json
import socket
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from dotenv import dotenv_values

HOST = 'vrjtweozeehadxfigdzh.supabase.co'
ROOT = Path(__file__).resolve().parent
configured = dotenv_values(ROOT.parent / 'backend' / '.env').get('SUPABASE_URL', '')
result = {
    'configured_host_matches': urlsplit(configured).hostname == HOST,
    'dns': None,
    'auth_health': None,
    'auth_settings': None,
}

try:
    result['dns'] = sorted({item[4][0] for item in socket.getaddrinfo(HOST, 443, type=socket.SOCK_STREAM)})
except OSError as error:
    result['dns'] = type(error).__name__

if isinstance(result['dns'], list):
    with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as client:
        for name, path in (('auth_health', '/auth/v1/health'), ('auth_settings', '/auth/v1/settings')):
            try:
                response = client.get(f'https://{HOST}{path}')
                result[name] = response.status_code
            except httpx.HTTPError as error:
                result[name] = type(error).__name__

(ROOT / 'e2e_test_supabase_dns_recheck.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result))
