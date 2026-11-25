"""Read-only Supabase service, schema and bucket checks. Never print keys or bodies."""
import json
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
env = dotenv_values(ROOT.parent / 'backend' / '.env')
base = (env.get('SUPABASE_URL') or '').rstrip('/')
host = urlsplit(base).hostname
output = {'host_matches_confirmed_project': host == 'vrjtweozeehadxfigdzh.supabase.co', 'checks': {}}

def request(client, name, path, headers, method='GET', **kwargs):
    try:
        output['checks'][name] = client.request(method, base + path, headers=headers, **kwargs).status_code
    except httpx.HTTPError as error:
        output['checks'][name] = type(error).__name__

with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as client:
    anon = env.get('SUPABASE_ANON_KEY') or ''
    service = env.get('SUPABASE_SERVICE_ROLE_KEY') or ''
    if base.startswith('https://') and host == 'vrjtweozeehadxfigdzh.supabase.co':
        if anon:
            request(client, 'auth_settings', '/auth/v1/settings', {'apikey': anon})
        else:
            output['checks']['auth_settings'] = 'missing_config'
        if service:
            headers = {'apikey': service, 'Authorization': f'Bearer {service}'}
            for table in ('profiles', 'orders', 'products', 'claims', 'conversations', 'agent_ratings',
                          'ai_call_logs', 'audit_log', 'policies', 'claim_videos', 'claim_video_frames'):
                request(client, table, f'/rest/v1/{table}', headers, 'HEAD', params={'limit': 0})
            request(client, 'claim_evidence_bucket', '/storage/v1/bucket/claim-evidence', headers)
        else:
            output['checks']['schema_and_bucket'] = 'missing_config'
    else:
        output['checks']['configuration'] = 'url_mismatch'

(ROOT / 'e2e_test_supabase_readonly_recheck.json').write_text(json.dumps(output, indent=2), encoding='utf-8')
print(json.dumps(output))
