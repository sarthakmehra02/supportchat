"""Start the real application with test-scoped settings and no provider egress."""
import os
import socket
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
for key in ('SUPABASE_URL', 'SUPABASE_ANON_KEY', 'SUPABASE_SERVICE_ROLE_KEY',
            'DATABASE_URL', 'NVIDIA_NIM_API_KEY', 'UPSTASH_REDIS_URL', 'UPSTASH_REDIS_TOKEN'):
    os.environ[key] = ''
for suffix in ('', '_2', '_3'):
    for field in ('USER', 'SECRET'):
        os.environ[f'SIGHTENGINE_API_{field}{suffix}'] = ''
os.environ.update(CLAIMS_TEST_MODE='1', ALLOW_DEV_AUTH='false', PYTHONUNBUFFERED='1')
os.environ['TEMP'] = os.environ['TMP'] = str(ROOT)

original_connect = socket.socket.connect
original_connect_ex = socket.socket.connect_ex


def loopback_only(connect):
    def guarded(sock, address):
        if isinstance(address, tuple) and address[0] in {'127.0.0.1', '::1', 'localhost'}:
            return connect(sock, address)
        raise OSError('QA harness blocked external networking')
    return guarded


socket.socket.connect = loopback_only(original_connect)
socket.socket.connect_ex = loopback_only(original_connect_ex)

from backend.db.supabase_client import DatabaseManager, db_manager
from backend.main import app

DatabaseManager._save_local_claims = lambda self: None
db_manager.client = None

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=8001, access_log=False)
