import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from backend.config import settings

TOKEN_PREFIX = 'dev_session_'
SIGNING_KEY = secrets.token_urlsafe(32)
ACCOUNTS = {
    'admin@example.com': 'admin',
    **{f'agent{i}@example.com': 'agent' for i in range(1, 3)},
    **{f'customer{i}@example.com': 'customer' for i in range(1, 6)},
}


def enabled():
    return bool(settings.ALLOW_DEV_AUTH and settings.DEV_AUTH_PASSWORD and not settings.SUPABASE_URL
                and not os.getenv('RENDER') and not os.getenv('VERCEL'))


def profile(email):
    role = ACCOUNTS.get(email)
    if not role:
        return None
    name = email.split('@', 1)[0]
    return {'id': f'dev_{name}', 'email': email, 'full_name': name, 'role': role,
            'is_active': True, 'must_change_password': False}


def issue(email):
    payload = {'sub': email, 'exp': datetime.now(timezone.utc) + timedelta(hours=8), 'aud': 'claimspro-development'}
    return TOKEN_PREFIX + jwt.encode(payload, SIGNING_KEY, algorithm='HS256')


def verify(token):
    if not enabled() or not token.startswith(TOKEN_PREFIX):
        return None
    try:
        payload = jwt.decode(token.removeprefix(TOKEN_PREFIX), SIGNING_KEY, algorithms=['HS256'],
                             audience='claimspro-development', options={'require': ['exp', 'sub', 'aud']})
    except jwt.InvalidTokenError:
        return None
    return profile(payload['sub'])
