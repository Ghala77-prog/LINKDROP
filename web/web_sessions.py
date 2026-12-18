import secrets
import time

SESSION_TTL = 600
browser_sessions = {}

def create_browser_session():
    token = secrets.token_urlsafe(32)
    browser_sessions[token] = {
        "created": time.time(),
        "expires": time.time() + SESSION_TTL,
    }
    return token

def valid_browser_session(token):
    session = browser_sessions.get(token)
    return bool(session and session["expires"] > time.time())
