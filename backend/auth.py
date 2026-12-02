"""CSV-backed sign-in and opaque in-memory sessions for the planning API.

Passwords use salted PBKDF2-HMAC-SHA256. Sessions and download tickets are
stored only by SHA-256 token digest and disappear when the process restarts.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from urllib.parse import urlsplit
import base64
import csv
import hashlib
import hmac
import math
import os
import re
import secrets
import time

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.base import BaseHTTPMiddleware

ROOT = Path(__file__).resolve().parent.parent
USERS_CSV = ROOT / 'data' / 'users.csv'
LEGACY_USER_COLUMNS = ('username', 'display_name', 'password_hash', 'active')
USER_COLUMNS = ('username', 'display_name', 'password', 'password_hash', 'active')
PBKDF2_ITERATIONS = 600_000
SESSION_TTL_SECONDS = 8 * 60 * 60
DOWNLOAD_TICKET_TTL_SECONDS = 30
LOGIN_RATE_LIMIT = 5
LOGIN_WINDOW_SECONDS = 60
MAX_SESSIONS, MAX_DOWNLOAD_TICKETS, MAX_RATE_BUCKETS = 5000, 10000, 5000
_SESSIONS: dict[str, dict] = {}
_DOWNLOAD_TICKETS: dict[str, dict] = {}
_LOGIN_ATTEMPTS: dict[tuple[str, str], deque] = {}
_LOCK = RLock()
_USERNAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
_TOKEN = re.compile(r'^[A-Za-z0-9_-]{32,128}$')
_DATASET_CSV = re.compile(r'^/datasets/(?:enterprise|fmcg1000)/[A-Za-z0-9][A-Za-z0-9_.-]*\.csv$')
_PUBLIC_GET = {'/', '/ui', '/health', '/docs', '/docs/oauth2-redirect', '/redoc', '/openapi.json'}


class AuthConfigurationError(ValueError):
    """The private user registry is missing or malformed; access fails closed."""


class AuthenticationError(Exception):
    pass


def users_csv_path(path=None) -> Path:
    if path is not None:
        return Path(path).expanduser().resolve()
    configured = os.getenv('USERS_CSV_PATH')
    candidate = Path(configured).expanduser() if configured else Path(USERS_CSV)
    if configured and not candidate.is_absolute():
        candidate = ROOT / candidate
    return candidate.resolve()


def normalize_username(username: str) -> str:
    value = username.strip()
    if not _USERNAME.fullmatch(value):
        raise ValueError('Username must contain one to sixty-four ASCII letters, digits, dots, underscores or hyphens')
    return value.casefold()


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode('ascii').rstrip('=')


def _decode(value: str) -> bytes:
    return base64.b64decode(value + '=' * (-len(value) % 4), altchars=b'-_', validate=True)


def _password_parts(encoded: str):
    try:
        algorithm, rounds, salt, digest = encoded.split('$')
        iterations = int(rounds)
        if algorithm != 'pbkdf2_sha256' or not 310_000 <= iterations <= 2_000_000:
            raise ValueError('Unsupported password hash')
        salt_bytes, digest_bytes = _decode(salt), _decode(digest)
        if not 16 <= len(salt_bytes) <= 64 or len(digest_bytes) != 32:
            raise ValueError('Invalid password hash')
        return iterations, salt_bytes, digest_bytes
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError('Invalid PBKDF2 password hash') from exc


def hash_password(password: str) -> str:
    if not isinstance(password, str) or not 1 <= len(password) <= 1024:
        raise ValueError('Password must contain between one and 1024 characters')
    salt = secrets.token_bytes(32)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, PBKDF2_ITERATIONS)
    return f'pbkdf2_sha256${PBKDF2_ITERATIONS}${_encode(salt)}${_encode(digest)}'


def verify_password(password: str, encoded: str) -> bool:
    if not isinstance(password, str) or not 1 <= len(password) <= 1024:
        return False
    try:
        iterations, salt, expected = _password_parts(encoded)
        actual = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, UnicodeError):
        return False


# Unknown and disabled accounts perform the same expensive check as valid rows.
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


def load_users(path=None) -> dict[str, dict]:
    # The optional password column is an administrative import input only.
    # Authentication remains hash-based, and plaintext is never returned.
    target = users_csv_path(path)
    users = {}
    try:
        if target.stat().st_size > 2_000_000:
            raise AuthConfigurationError('User registry exceeds its supported size')
        with target.open('r', newline='', encoding='utf-8-sig') as stream:
            reader = csv.DictReader(stream)
            columns = reader.fieldnames or []
            if len(columns) != len(set(columns)) or set(columns) not in (set(LEGACY_USER_COLUMNS), set(USER_COLUMNS)):
                raise AuthConfigurationError('User registry requires username, display_name, password_hash and active; password is optional')
            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    raise AuthConfigurationError('Malformed user registry row')
                if not any(row.values()):
                    continue
                username = row['username'].strip()
                key = normalize_username(username)
                if key in users:
                    raise AuthConfigurationError('Duplicate case-insensitive username in user registry')
                display_name = row['display_name'].strip()
                if not 1 <= len(display_name) <= 120 or re.search(r'[\x00-\x1f\x7f]', display_name):
                    raise AuthConfigurationError('Invalid user display name')
                password_hash = row['password_hash'].strip()
                _password_parts(password_hash)
                active = row['active'].strip().casefold()
                if active not in {'true', 'false', '1', '0', 'yes', 'no'}:
                    raise AuthConfigurationError('User active flag must be true or false')
                users[key] = {'username': username, 'display_name': display_name,
                              'password_hash': password_hash, 'active': active in {'true', '1', 'yes'}}
                if len(users) > 10_000:
                    raise AuthConfigurationError('User registry contains too many rows')
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        if isinstance(exc, AuthConfigurationError):
            raise
        raise AuthConfigurationError('Cannot read a valid private user registry') from exc
    return users


def ensure_initial_user(path=None) -> dict[str, dict]:
    target = users_csv_path(path)
    if target.exists():
        users = load_users(target)
        if users:
            return users

    username = os.getenv('INITIAL_ADMIN_USERNAME', '').strip()
    password = os.getenv('INITIAL_ADMIN_PASSWORD', '')
    if not username and not password:
        return load_users(target)
    if not username or not password:
        raise AuthConfigurationError('Initial administrator credentials are incomplete')
    try:
        key = normalize_username(username)
        if not 1 <= len(password) <= 1024:
            raise ValueError('Invalid password length')
        password_hash = hash_password(password)
    except ValueError as exc:
        raise AuthConfigurationError('Initial administrator configuration is invalid') from exc

    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with target.open('x', newline='', encoding='utf-8') as stream:
            writer = csv.DictWriter(stream, fieldnames=USER_COLUMNS)
            writer.writeheader()
            writer.writerow({'username': username, 'display_name': username, 'password': '',
                             'password_hash': password_hash, 'active': 'true'})
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError:
        return load_users(target)
    return load_users(target)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode('ascii')).hexdigest()


def _fingerprint(user: dict) -> str:
    value = user['username'].casefold() + '\0' + user['password_hash'] + '\0' + str(user['active'])
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def _revoke(session_hash):
    with _LOCK:
        _SESSIONS.pop(session_hash, None)
        for key in [key for key, ticket in _DOWNLOAD_TICKETS.items() if ticket['session_hash'] == session_hash]:
            _DOWNLOAD_TICKETS.pop(key, None)


def _purge(now):
    for key in [key for key, session in _SESSIONS.items() if session['expires_at'] <= now]:
        _revoke(key)
    for key in [key for key, ticket in _DOWNLOAD_TICKETS.items() if ticket['expires_at'] <= now]:
        _DOWNLOAD_TICKETS.pop(key, None)
    while len(_SESSIONS) > MAX_SESSIONS:
        _revoke(next(iter(_SESSIONS)))
    while len(_DOWNLOAD_TICKETS) > MAX_DOWNLOAD_TICKETS:
        _DOWNLOAD_TICKETS.pop(next(iter(_DOWNLOAD_TICKETS)), None)


def _validate_session(session_hash: str) -> dict:
    with _LOCK:
        stored = _SESSIONS.get(session_hash)
        session = dict(stored) if stored else None
    if not session or session['expires_at'] <= time.time():
        _revoke(session_hash)
        raise AuthenticationError()
    path = users_csv_path()
    if session['users_path'] != str(path):
        _revoke(session_hash)
        raise AuthenticationError()
    user = load_users(path).get(session['username_key'])
    if not user or not user['active'] or not hmac.compare_digest(session['fingerprint'], _fingerprint(user)):
        _revoke(session_hash)
        raise AuthenticationError()
    return {'user': {'username': user['username'], 'display_name': user['display_name']},
            'expires_at': session['expires_at'], 'session_hash': session_hash}


def _iso(expires_at):
    return datetime.fromtimestamp(expires_at, timezone.utc).isoformat(timespec='seconds')


def _rate_limit(request: Request, username_key: str):
    now = time.time()
    address = request.client.host if request.client else 'unknown'
    key = (address, username_key)
    with _LOCK:
        for bucket_key in [bucket_key for bucket_key, values in _LOGIN_ATTEMPTS.items()
                           if not values or values[-1] <= now - LOGIN_WINDOW_SECONDS]:
            _LOGIN_ATTEMPTS.pop(bucket_key, None)
        attempts = _LOGIN_ATTEMPTS.setdefault(key, deque())
        while attempts and attempts[0] <= now - LOGIN_WINDOW_SECONDS:
            attempts.popleft()
        if len(attempts) >= LOGIN_RATE_LIMIT:
            retry = max(1, math.ceil(attempts[0] + LOGIN_WINDOW_SECONDS - now))
            raise HTTPException(429, 'Too many sign-in attempts. Try again shortly.', headers={'Retry-After': str(retry)})
        attempts.append(now)
        while len(_LOGIN_ATTEMPTS) > MAX_RATE_BUCKETS:
            _LOGIN_ATTEMPTS.pop(next(iter(_LOGIN_ATTEMPTS)), None)


def _valid_download_path(path: str) -> bool:
    try:
        parts = urlsplit(path)
        return (not any((parts.scheme, parts.netloc, parts.query, parts.fragment)) and
                len(path) <= 180 and '..' not in path and bool(_DATASET_CSV.fullmatch(path)))
    except (ValueError, TypeError):
        return False


def _ticket_context(token: str, path: str) -> dict:
    if not _TOKEN.fullmatch(token):
        raise AuthenticationError()
    with _LOCK:
        ticket = _DOWNLOAD_TICKETS.pop(_digest(token), None)
    if not ticket or ticket['expires_at'] <= time.time() or ticket['path'] != path:
        raise AuthenticationError()
    return _validate_session(ticket['session_hash'])


def get_current_user(request: Request) -> dict:
    user = getattr(request.state, 'auth_user', None)
    if not user:
        raise HTTPException(401, 'Authentication required', headers={'WWW-Authenticate': 'Bearer'})
    return dict(user)


require_user = get_current_user


def _error(status, detail):
    headers = {'Cache-Control': 'no-store', 'Pragma': 'no-cache', 'Referrer-Policy': 'no-referrer'}
    if status == 401:
        headers['WWW-Authenticate'] = 'Bearer'
    return JSONResponse({'detail': detail}, status_code=status, headers=headers)


class AuthenticationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path, method = request.url.path, request.method
        public = (method == 'OPTIONS' or (method == 'POST' and path == '/auth/login') or
                  (method in {'GET', 'HEAD'} and (path in _PUBLIC_GET or path.startswith('/ui/'))))
        if public:
            response = await call_next(request)
            if path == '/auth/login':
                response.headers['Cache-Control'] = 'no-store'
                response.headers['Pragma'] = 'no-cache'
            return response
        try:
            tickets = request.query_params.getlist('download_ticket')
            if tickets and method == 'GET' and _valid_download_path(path):
                if len(tickets) != 1:
                    raise AuthenticationError()
                context = _ticket_context(tickets[0], path)
            else:
                header = request.headers.get('authorization', '').split()
                if len(header) != 2 or header[0].casefold() != 'bearer' or not _TOKEN.fullmatch(header[1]):
                    raise AuthenticationError()
                context = _validate_session(_digest(header[1]))
        except AuthenticationError:
            return _error(401, 'Authentication required')
        except AuthConfigurationError:
            return _error(503, 'User authentication is unavailable')
        request.state.auth_user = context['user']
        request.state.auth_session_hash = context['session_hash']
        request.state.auth_expires_at = context['expires_at']
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Referrer-Policy'] = 'no-referrer'
        return response


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    username: str = Field(max_length=64)
    password: str = Field(max_length=1024)


class DownloadTicketRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    path: str = Field(min_length=1, max_length=180)


def install_auth(app):
    """Install before CORS so authentication errors receive the configured CORS headers."""
    if getattr(app.state, 'authentication_installed', False):
        return
    app.state.authentication_installed = True
    router = APIRouter(prefix='/auth', tags=['Authentication'])

    @router.post('/login')
    def login(body: LoginRequest, request: Request):
        try:
            key = normalize_username(body.username)
        except ValueError:
            key = body.username.strip().casefold()
        _rate_limit(request, key)
        try:
            path = users_csv_path()
            user = ensure_initial_user(path).get(key)
        except AuthConfigurationError as exc:
            raise HTTPException(503, 'User authentication is unavailable') from exc
        encoded = user['password_hash'] if user and user['active'] else _DUMMY_PASSWORD_HASH
        correct = verify_password(body.password, encoded)
        if not user or not user['active'] or not correct:
            raise HTTPException(401, 'Invalid username or password', headers={'WWW-Authenticate': 'Bearer'})
        token, now = secrets.token_urlsafe(32), time.time()
        expires_at = now + SESSION_TTL_SECONDS
        with _LOCK:
            _SESSIONS[_digest(token)] = {'username_key': key, 'fingerprint': _fingerprint(user),
                                        'users_path': str(path), 'expires_at': expires_at}
            _purge(now)
        return {'access_token': token, 'token_type': 'bearer', 'expires_at': _iso(expires_at),
                'user': {'username': user['username'], 'display_name': user['display_name']}}

    @router.get('/me')
    def me(request: Request):
        return {'user': get_current_user(request), 'expires_at': _iso(request.state.auth_expires_at)}

    @router.post('/logout', status_code=204)
    def logout(request: Request):
        _revoke(request.state.auth_session_hash)
        return Response(status_code=204)

    @router.post('/download-ticket')
    def download_ticket(body: DownloadTicketRequest, request: Request):
        if not _valid_download_path(body.path):
            raise HTTPException(422, 'Only existing dataset CSV download paths are allowed')
        parts = body.path.split('/')
        dataset_directory = ROOT / 'data' / ('enterprise_europe' if parts[2] == 'enterprise' else 'enterprise_fmcg_1000')
        if not (dataset_directory / parts[3]).is_file():
            raise HTTPException(404, 'Dataset file not found')
        token, now = secrets.token_urlsafe(32), time.time()
        with _LOCK:
            _DOWNLOAD_TICKETS[_digest(token)] = {'path': body.path, 'session_hash': request.state.auth_session_hash,
                                                'expires_at': min(now + DOWNLOAD_TICKET_TTL_SECONDS, request.state.auth_expires_at)}
            _purge(now)
        return {'url': body.path + '?download_ticket=' + token}

    app.include_router(router)
    app.add_middleware(AuthenticationMiddleware)
