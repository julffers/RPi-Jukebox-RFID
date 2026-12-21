"""
Optional password protection for the Web App and the HTTP API

When a password is set, every request below ``/api/`` needs a session cookie, except the
paths in :data:`PUBLIC_PATHS`. The Web App asks for the password and gets the cookie from
``POST /api/v1/auth/login``. The static files of the Web App stay public, they contain no data.

The password is stored as scrypt hash in jukebox.yaml (``webapp.access``). Session cookies are
signed with a secret and the password hash: changing the password ends all sessions.
Remove ``webapp.access`` from jukebox.yaml to switch the protection off without the password.

The command line tools on the Phoniebox (``run_rpc_tool.py``, ``run_publicity_sniffer.py``, ``pbc``)
have no session. They read a token from :data:`CLIENT_TOKEN_FILE`, which only the user running the
Jukebox can read, and send it as ``Authorization: Bearer``. Requests from localhost are not trusted
as such, because nginx forwards the requests of all browsers from there.
"""

import base64
import hashlib
import hmac
import logging
import os
import secrets
import threading
import time
from typing import Optional

logger = logging.getLogger('jb.api.access')

COOKIE_NAME = 'phoniebox_session'
SESSION_SECONDS = 180 * 24 * 3600
#: Token for the command line tools, exists only while a password is set
CLIENT_TOKEN_FILE = os.path.abspath(os.path.join(
    os.path.dirname(os.path.realpath(__file__)), '../../../../shared/settings/api_token'))
MIN_PASSWORD_LENGTH = 4
MAX_PASSWORD_LENGTH = 128

#: Paths that never need a session
PUBLIC_PATHS = frozenset((
    '/api/v1/health',
    '/api/v1/auth',
    '/api/v1/auth/login',
    '/api/v1/auth/logout',
    # The browser returns here from Spotify; the request is protected by the OAuth state
    '/api/v1/spotify/oauth/callback',
))

# scrypt parameters: about 16 MiB and well below a second on a Raspberry Pi Zero 2 W
SCRYPT_N = 2 ** 14
SCRYPT_R = 8
SCRYPT_P = 1

#: After this many wrong passwords within LOCK_WINDOW_SECONDS, logins are refused for LOCK_SECONDS
MAX_FAILURES = 10
LOCK_WINDOW_SECONDS = 300
LOCK_SECONDS = 60


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode('ascii').rstrip('=')


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt = salt if salt is not None else secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode('utf-8'), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return f'scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}'


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split('$')
        if scheme != 'scrypt':
            return False
        actual = hashlib.scrypt(password.encode('utf-8'), salt=_unb64(salt), n=int(n), r=int(r), p=int(p),
                                dklen=len(_unb64(digest)))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, _unb64(digest))


def validate_new_password(password) -> str:
    if not isinstance(password, str) or not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValueError(f'The password must have {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters')
    return password


class AccessControl:
    """Password, session tokens and login throttling

    :param cfg: The jukebox.yaml configuration handler
    :param clock: Time source, for tests
    :param client_token_file: Where to store the token for the command line tools, None for nowhere
    """

    def __init__(self, cfg, clock=time.time, client_token_file=None):
        self._cfg = cfg
        self._clock = clock
        self._client_token_file = client_token_file
        self._lock = threading.Lock()
        self._failures = []
        self._locked_until = 0.0
        self._write_client_token()

    # Configuration --------------------------------------------------------
    def _password_hash(self) -> Optional[str]:
        value = self._cfg.getn('webapp', 'access', 'password_hash', default=None)
        return value if isinstance(value, str) and value else None

    @property
    def enabled(self) -> bool:
        return self._password_hash() is not None

    def _secret(self) -> bytes:
        secret = self._cfg.getn('webapp', 'access', 'secret', default=None)
        if not isinstance(secret, str) or len(secret) < 32:
            secret = secrets.token_hex(32)
            with self._cfg:
                self._cfg.setn('webapp', 'access', 'secret', value=secret)
                self._cfg.save(only_if_changed=True)
        return secret.encode('ascii')

    def set_password(self, password: str) -> None:
        password = validate_new_password(password)
        with self._cfg:
            self._cfg.setn('webapp', 'access', 'password_hash', value=hash_password(password))
            # A new secret ends all sessions, including those of the old password
            self._cfg.setn('webapp', 'access', 'secret', value=secrets.token_hex(32))
            self._cfg.save(only_if_changed=True)
        self._write_client_token()
        logger.info("Access protection: password set")

    def disable(self) -> None:
        with self._cfg:
            access = self._cfg.getn('webapp', 'access', default=None)
            if access is not None:
                self._cfg['webapp']['access'] = {}
                self._cfg.save(only_if_changed=True)
        self._write_client_token()
        logger.info("Access protection: switched off")

    # Command line tools ---------------------------------------------------
    def client_token(self) -> str:
        message = f'local-client|{self._password_hash()}'.encode('utf-8')
        return _b64(hmac.new(self._secret(), message, hashlib.sha256).digest())

    def client_allowed(self, authorization: Optional[str]) -> bool:
        """True if the ``Authorization`` header carries the token of the command line tools"""
        if not authorization or not self.enabled:
            return False
        scheme, _, token = authorization.partition(' ')
        return scheme.lower() == 'bearer' and hmac.compare_digest(
            token.strip().encode('utf-8'), self.client_token().encode('ascii'))

    def _write_client_token(self) -> None:
        if self._client_token_file is None:
            return
        temp_file = f'{self._client_token_file}.tmp'
        try:
            if not self.enabled:
                if os.path.exists(self._client_token_file):
                    os.remove(self._client_token_file)
                return
            if os.path.exists(temp_file):
                os.remove(temp_file)
            # Never readable for others, not even for a moment
            with os.fdopen(os.open(temp_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as stream:
                stream.write(self.client_token() + '\n')
            os.replace(temp_file, self._client_token_file)
        except OSError as error:
            logger.error(f"Could not update the token for the command line tools: {error}")

    # Sessions -------------------------------------------------------------
    def _signature(self, expires: int) -> str:
        message = f'{expires}|{self._password_hash()}'.encode('utf-8')
        return _b64(hmac.new(self._secret(), message, hashlib.sha256).digest())

    def create_token(self) -> str:
        expires = int(self._clock()) + SESSION_SECONDS
        return f'v1.{expires}.{self._signature(expires)}'

    def token_valid(self, token: Optional[str]) -> bool:
        if not token or not self.enabled:
            return False
        try:
            version, expires, signature = token.split('.')
            expires = int(expires)
        except ValueError:
            return False
        if version != 'v1' or expires < self._clock():
            return False
        return hmac.compare_digest(signature, self._signature(expires))

    def request_allowed(self, path: str, cookie: Optional[str]) -> bool:
        if path in PUBLIC_PATHS or not self.enabled:
            return True
        return self.token_valid(cookie)

    # Login ----------------------------------------------------------------
    def login_locked(self) -> bool:
        with self._lock:
            return self._clock() < self._locked_until

    def check_login(self, password) -> bool:
        """True if *password* is right. Counts failures; see :meth:`login_locked`"""
        stored = self._password_hash()
        ok = stored is not None and isinstance(password, str) and verify_password(password, stored)
        with self._lock:
            now = self._clock()
            if ok:
                self._failures.clear()
                return True
            self._failures = [t for t in self._failures if now - t < LOCK_WINDOW_SECONDS] + [now]
            if len(self._failures) >= MAX_FAILURES:
                self._locked_until = now + LOCK_SECONDS
                self._failures.clear()
                logger.warning(f"Access protection: too many wrong passwords, logins locked for {LOCK_SECONDS} s")
        return False
