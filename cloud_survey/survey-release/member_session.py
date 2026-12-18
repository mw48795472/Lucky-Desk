"""Shared cookie and owner checks for the private, account-bound RPCs."""
from http.cookies import SimpleCookie
import re

import accounts


class SessionError(Exception):
    def __init__(self, status):
        self.status = status


def session(env, prefix, headers, authenticate, db_client):
    # Username and member-email accounts use an opaque cookie. The database
    # verifies its digest, expiry, server proof and actor together on each call.
    # The legacy owner email path needs the original JWT refresh logic instead.
    token = SimpleCookie(env.get('HTTP_COOKIE', '')).get(prefix + 'account')
    actor = env.get('HTTP_X_LUCKY_ACCOUNT', '')
    if token and token.value:
        if not accounts.valid_token(token.value):
            raise SessionError(401)
        if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{3,31}', actor):
            raise SessionError(409)
        sid, remote = accounts.digest(token.value), db_client()
    else:
        if actor != '@email':
            raise SessionError(401)
        remote, state = authenticate(env, 'status', {}, headers)
        if not state or state.get('access') != 'owner' or state.get('name'):
            raise SessionError(403)
        sid = None
    return remote, dict(guard=accounts.mac('lucky.accounts.rpc.v1'), sid=sid, actor=actor)
