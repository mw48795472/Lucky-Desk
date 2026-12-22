"""Sign a browser in after web_handoff has redeemed a one-time app code.

The redeemed code is the proof, as a mailed code is in account_recovery. The
session comes from the same begin-login and login RPCs as a password login, so
the database applies its own attempt limit and account checks.
"""
import secrets

import accounts
import web_handoff


def start_session(db, cookie, username):
    """Set-Cookie values for a new session, or [] when the account is gone."""
    salt = accounts.call(db, 'begin-login', username=username).get('salt')
    if not salt:
        return []
    token = secrets.token_hex(32)
    # The salt changes with every password change, so a race is refused here.
    accounts.call(db, 'login', username=username, session=accounts.digest(token), salt=salt)
    return [value for _, value in (cookie('account', token, accounts.SESSION_SECONDS),
                                   cookie('access', '', 0), cookie('refresh', '', 0))]


def handle(env, fields, prefix, headers, authenticate, db_client, cookie):
    if fields.get('action') == 'redeem':
        # No session exists yet: share the per-client login limit.
        client = env.get('HTTP_X_VERCEL_FORWARDED_FOR') or env.get('REMOTE_ADDR') or 'unknown'
        accounts.call(db_client(), 'throttle', client=accounts.mac('client:login:' + client), action='login')
    status, value, cookies = web_handoff.handle(
        env, fields, prefix, headers, authenticate, db_client,
        lambda username: start_session(db_client(), cookie, username))
    headers.extend(('Set-Cookie', item) for item in cookies)
    return status, value
