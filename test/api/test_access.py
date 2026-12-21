import json
import logging
import logging.handlers
import tempfile
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import pytest
import tornado.testing
import tornado.websocket
from ruamel.yaml import YAML

import jukebox.api.access as access_module
import jukebox.cfghandler as cfghandler
from jukebox.api.access import AccessControl, COOKIE_NAME
from jukebox.api.server import EventBroker, make_application
from jukebox.library import MusicLibrary
from jukebox.rpc.client_token import authorization_headers


@pytest.fixture(autouse=True)
def fast_scrypt(monkeypatch):
    # Keep the tests fast, the format stores the parameters
    monkeypatch.setattr(access_module, 'SCRYPT_N', 2 ** 4)


def make_cfg(tmp_path, content='webapp:\n  show_covers: true\n'):
    path = tmp_path / 'jukebox.yaml'
    path.write_text(content)
    handler = cfghandler.ConfigHandler(f'access-{tmp_path.name}')
    cfghandler.load_yaml(handler, str(path))
    return handler


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


def test_password_hash_roundtrip():
    stored = access_module.hash_password('geheim')
    assert stored.startswith('scrypt$')
    assert access_module.verify_password('geheim', stored)
    assert not access_module.verify_password('Geheim', stored)
    assert not access_module.verify_password('geheim', 'broken')


def test_disabled_without_password(tmp_path):
    access = AccessControl(make_cfg(tmp_path))
    assert access.enabled is False
    assert access.request_allowed('/api/v1/rpc', None)


def test_tokens(tmp_path):
    clock = Clock()
    access = AccessControl(make_cfg(tmp_path), clock=clock)
    access.set_password('geheim')

    token = access.create_token()
    assert access.token_valid(token)
    assert access.request_allowed('/api/v1/rpc', token)
    assert not access.request_allowed('/api/v1/rpc', None)
    assert not access.request_allowed('/api/v1/rpc', token + 'x')
    assert not access.request_allowed('/api/v1/rpc', 'v1.abc.def')
    assert access.request_allowed('/api/v1/health', None)

    clock.now += access_module.SESSION_SECONDS + 1
    assert not access.token_valid(token)


def test_new_password_ends_sessions_and_is_saved(tmp_path):
    cfg = make_cfg(tmp_path)
    access = AccessControl(cfg)
    access.set_password('geheim')
    token = access.create_token()

    access.set_password('anders')
    assert not access.token_valid(token)
    text = (tmp_path / 'jukebox.yaml').read_text()
    saved = YAML(typ='safe').load(text)
    assert saved['webapp']['access']['password_hash'].startswith('scrypt$')
    assert saved['webapp']['show_covers'] is True
    assert 'anders' not in text


def test_disable(tmp_path):
    access = AccessControl(make_cfg(tmp_path))
    access.set_password('geheim')
    access.disable()
    assert access.enabled is False


@pytest.mark.parametrize('password', ['', 'abc', 'x' * 129, None, 1234])
def test_invalid_new_password(tmp_path, password):
    with pytest.raises(ValueError):
        AccessControl(make_cfg(tmp_path)).set_password(password)


def test_login_lock_after_many_failures(tmp_path):
    clock = Clock()
    access = AccessControl(make_cfg(tmp_path), clock=clock)
    access.set_password('geheim')

    for _ in range(access_module.MAX_FAILURES):
        assert access.check_login('falsch') is False
    assert access.login_locked()

    clock.now += access_module.LOCK_SECONDS + 1
    assert not access.login_locked()
    assert access.check_login('geheim') is True


class AccessHttpTest(tornado.testing.AsyncHTTPTestCase):
    def get_app(self):
        self.tmp = tempfile.TemporaryDirectory()
        path = f'{self.tmp.name}/jukebox.yaml'
        with open(path, 'w') as stream:
            stream.write('webapp:\n  show_covers: true\n')
        self.cfg = cfghandler.ConfigHandler('access-http')
        cfghandler.load_yaml(self.cfg, path)
        self.patcher = mock.patch.object(access_module, 'SCRYPT_N', 2 ** 4)
        self.patcher.start()
        self.access = AccessControl(self.cfg)
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.library = MusicLibrary(lambda: self.tmp.name, lambda: 'update-1')
        return make_application(
            EventBroker(),
            self.executor,
            lambda request: {'result': 'ok', 'id': request.get('id')},
            library=self.library,
            spotify_service=mock.MagicMock(),
            access=self.access,
        )

    def tearDown(self):
        self.executor.shutdown(wait=True)
        self.patcher.stop()
        self.tmp.cleanup()
        super().tearDown()

    def rpc(self, cookie=None):
        headers = {'Content-Type': 'application/json'}
        if cookie:
            headers['Cookie'] = f'{COOKIE_NAME}={cookie}'
        return self.fetch('/api/v1/rpc', method='POST', headers=headers,
                          body=json.dumps({'id': 1, 'package': 'x', 'plugin': 'y', 'kwargs': {}}))

    def post_json(self, url, body, method='POST', cookie=None):
        headers = {'Content-Type': 'application/json'}
        if cookie:
            headers['Cookie'] = f'{COOKIE_NAME}={cookie}'
        return self.fetch(url, method=method, headers=headers, body=json.dumps(body))

    @staticmethod
    def session_cookie(response):
        for header in response.headers.get_list('Set-Cookie'):
            if header.startswith(f'{COOKIE_NAME}='):
                return header.split(';', 1)[0].split('=', 1)[1].strip('"')
        return None

    def test_everything_is_open_without_password(self):
        assert self.rpc().code == 200
        state = self.fetch('/api/v1/auth')
        assert json.loads(state.body) == {'enabled': False, 'authenticated': True}

    def test_set_password_login_and_logout(self):
        response = self.post_json('/api/v1/auth/password', {'password': 'geheim'}, method='PUT')
        assert response.code == 200
        own_cookie = self.session_cookie(response)
        set_cookie = response.headers.get_list('Set-Cookie')[0]
        assert 'HttpOnly' in set_cookie and 'SameSite=Lax' in set_cookie

        # The browser that set the password stays logged in, others are not
        assert self.rpc(own_cookie).code == 200
        assert self.rpc().code == 401
        assert self.fetch('/api/v1/health').code == 200
        assert json.loads(self.fetch('/api/v1/auth').body) == {'enabled': True, 'authenticated': False}

        wrong = self.post_json('/api/v1/auth/login', {'password': 'falsch'})
        assert wrong.code == 401
        login = self.post_json('/api/v1/auth/login', {'password': 'geheim'})
        assert login.code == 200
        cookie = self.session_cookie(login)
        assert self.rpc(cookie).code == 200
        state = self.fetch('/api/v1/auth', headers={'Cookie': f'{COOKIE_NAME}={cookie}'})
        assert json.loads(state.body) == {'enabled': True, 'authenticated': True}

        logout = self.post_json('/api/v1/auth/logout', {})
        assert logout.code == 200
        assert 'Max-Age=0' in logout.headers.get_list('Set-Cookie')[0] or \
            'expires=' in logout.headers.get_list('Set-Cookie')[0].lower()

    def test_password_cannot_be_changed_or_removed_without_session(self):
        self.access.set_password('geheim')
        assert self.post_json('/api/v1/auth/password', {'password': 'meins'}, method='PUT').code == 401
        assert self.fetch('/api/v1/auth/password', method='DELETE').code == 401
        assert self.access.enabled

        cookie = self.access.create_token()
        removed = self.fetch('/api/v1/auth/password', method='DELETE',
                             headers={'Cookie': f'{COOKIE_NAME}={cookie}'})
        assert removed.code == 200
        assert self.rpc().code == 200

    def test_login_needs_json(self):
        self.access.set_password('geheim')
        form = self.fetch('/api/v1/auth/login', method='POST', body='password=geheim',
                          headers={'Content-Type': 'application/x-www-form-urlencoded'})
        assert form.code == 415

    def test_short_password_is_rejected(self):
        response = self.post_json('/api/v1/auth/password', {'password': 'abc'}, method='PUT')
        assert response.code == 400
        assert not self.access.enabled

    def test_library_and_logs_are_protected(self):
        self.access.set_password('geheim')
        assert self.fetch('/api/v1/library/entries?folder=').code == 401
        assert self.fetch('/api/v1/logs/app.log').code == 401

    @tornado.testing.gen_test
    async def test_event_socket_needs_session(self):
        self.access.set_password('geheim')
        url = f'ws://127.0.0.1:{self.get_http_port()}/api/v1/events'
        with pytest.raises(tornado.httpclient.HTTPClientError) as error:
            await tornado.websocket.websocket_connect(url)
        assert error.value.code == 401

        request = tornado.httpclient.HTTPRequest(
            url, headers={'Cookie': f'{COOKIE_NAME}={self.access.create_token()}'})
        connection = await tornado.websocket.websocket_connect(request)
        connection.close()

    @tornado.testing.gen_test
    async def test_event_socket_accepts_client_token(self):
        self.access.set_password('geheim')
        connection = await tornado.websocket.websocket_connect(tornado.httpclient.HTTPRequest(
            f'ws://127.0.0.1:{self.get_http_port()}/api/v1/events',
            headers={'Authorization': f'Bearer {self.access.client_token()}'}))
        connection.close()

    def test_rpc_accepts_only_the_client_token(self):
        self.access.set_password('geheim')
        body = json.dumps({'id': 1, 'package': 'x', 'plugin': 'y', 'kwargs': {}})

        def code(authorization):
            return self.fetch('/api/v1/rpc', method='POST', body=body, headers={
                'Content-Type': 'application/json', 'Authorization': authorization}).code

        token = self.access.client_token()
        assert code(f'Bearer {token}') == 200
        assert code('Bearer wrong') == 401
        assert code('Bearer ') == 401
        assert code(f'Basic {token}') == 401
        # A session cookie is no client token and vice versa
        assert code(f'Bearer {self.access.create_token()}') == 401
        assert self.rpc(token).code == 401


def test_log_file_download(tmp_path):
    jb = logging.getLogger('jb')
    handler = logging.handlers.RotatingFileHandler(tmp_path / 'app.log')
    handler.name = 'debug_file_handler'
    jb.addHandler(handler)
    try:
        (tmp_path / 'app.log').write_text('line 1\nline 2\n')

        class Test(tornado.testing.AsyncHTTPTestCase):
            def get_app(self):
                self.executor = ThreadPoolExecutor(max_workers=1)
                return make_application(EventBroker(), self.executor, lambda r: {},
                                        library=mock.MagicMock(), spotify_service=mock.MagicMock())

            def runTest(self):
                response = self.fetch('/api/v1/logs/app.log')
                assert response.code == 200
                assert response.body == b'line 1\nline 2\n'
                assert response.headers['Content-Type'].startswith('text/plain')
                assert self.fetch('/api/v1/logs/errors.log').code == 404
                assert self.fetch('/api/v1/logs/..%2Fjukebox.yaml').code == 404
                self.executor.shutdown(wait=True)

        result = Test().run()
        assert result.wasSuccessful(), result.errors + result.failures
    finally:
        jb.removeHandler(handler)
        handler.close()


def test_client_token_file_follows_the_password(tmp_path):
    token_file = tmp_path / 'api_token'
    cfg = make_cfg(tmp_path)
    access = AccessControl(cfg, client_token_file=str(token_file))
    assert not token_file.exists()

    access.set_password('geheim')
    first = token_file.read_text().strip()
    assert token_file.stat().st_mode & 0o777 == 0o600
    assert access.client_allowed(f'Bearer {first}')

    # Restart: the same token is written again
    token_file.unlink()
    access = AccessControl(cfg, client_token_file=str(token_file))
    assert token_file.read_text().strip() == first

    access.set_password('anders')
    assert token_file.read_text().strip() != first
    assert not access.client_allowed(f'Bearer {first}')

    access.disable()
    assert not token_file.exists()
    assert not access.client_allowed(f'Bearer {first}')


def test_client_token_is_only_sent_to_the_phoniebox(tmp_path):
    token_file = tmp_path / 'api_token'
    url = 'http://localhost:5556/api/v1/rpc'
    assert authorization_headers(url, str(token_file)) == {}
    token_file.write_text('secret\n')
    assert authorization_headers(url, str(token_file)) == {'Authorization': 'Bearer secret'}
    assert authorization_headers('ws://127.0.0.1:5556/api/v1/events', str(token_file)) != {}
    assert authorization_headers('http://phoniebox.local/api/v1/rpc', str(token_file)) == {}
    assert authorization_headers('http://localhost.example.org/api/v1/rpc', str(token_file)) == {}
