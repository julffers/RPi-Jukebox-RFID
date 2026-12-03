"""Library folders with spotify.txt (Version 2 format): parsing, Spotify playback, second swipe and resume"""
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import components.player
import jukebox.publishing as publishing
from components.player.backends import spotify as spotify_backend
from components.player.backends.mpd import PlayerMPD
from components.player.backends.spotify import SpotifyPlayer
from components.player.coordinator import PlayerCoordinator
from components.player.spotify import SpotifyError, read_spotify_folder, spotify_uri_from_reference


# ---------------------------------------------------------------------------
# spotify.txt
# ---------------------------------------------------------------------------


@pytest.mark.parametrize('reference, uri', [
    ('spotify:album:4aawyAB9vmqN3uQ7FjRGTy', 'spotify:album:4aawyAB9vmqN3uQ7FjRGTy'),
    ('spotify:playlist:37i9dQZF1DX0XUsuxWHRQd', 'spotify:playlist:37i9dQZF1DX0XUsuxWHRQd'),
    ('spotify:track:6rqhFgbbKwnb9MLmUQDhG6', 'spotify:track:6rqhFgbbKwnb9MLmUQDhG6'),
    ('spotify:artist:0OdUWJ0sBjDrqHygGUXeCF', 'spotify:artist:0OdUWJ0sBjDrqHygGUXeCF'),
    # Old playlist URIs, common in Version 2 installations
    ('spotify:user:spotify:playlist:37i9dQZF1DX0XUsuxWHRQd', 'spotify:playlist:37i9dQZF1DX0XUsuxWHRQd'),
    ('https://open.spotify.com/album/4aawyAB9vmqN3uQ7FjRGTy?si=abc', 'spotify:album:4aawyAB9vmqN3uQ7FjRGTy'),
    ('https://open.spotify.com/intl-de/playlist/37i9dQZF1DX0XUsuxWHRQd', 'spotify:playlist:37i9dQZF1DX0XUsuxWHRQd'),
    ('https://open.spotify.com/user/someone/playlist/37i9dQZF1DX0XUsuxWHRQd',
     'spotify:playlist:37i9dQZF1DX0XUsuxWHRQd'),
    ('  spotify:album:abc  ', 'spotify:album:abc'),
    ('spotify:show:abc', None),
    ('spotify:album:', None),
    ('https://example.com/album/abc', None),
    ('Hoerspiel', None),
])
def test_spotify_uri_from_reference(reference, uri):
    assert spotify_uri_from_reference(reference) == uri


def test_read_spotify_folder(tmp_path):
    (tmp_path / 'spotify.txt').write_text('# Bibi und Tina\n\nspotify:album:abc\nspotify:album:other\n')
    assert read_spotify_folder(str(tmp_path)) == 'spotify:album:abc'


def test_read_spotify_folder_invalid_or_missing(tmp_path):
    assert read_spotify_folder(str(tmp_path)) is None
    (tmp_path / 'spotify.txt').write_text('not a link\n')
    assert read_spotify_folder(str(tmp_path)) is None
    assert read_spotify_folder(str(tmp_path / 'missing')) is None


# ---------------------------------------------------------------------------
# Coordinator: routing, second swipe, resume
# ---------------------------------------------------------------------------


class FakeFolderBackend:
    """The default (MPD) backend: plays local folders and stores the status of all folders"""

    def __init__(self):
        self.external_folder_player = None
        self.status = {}
        self.options = {}
        self.attached = None
        self.second_swipe_action = 'toggle'
        self.calls = []

    def set_active(self, active):
        pass

    def stop(self):
        self.calls.append('stop')

    def is_second_swipe(self, folder):
        return False

    def play_folder(self, folder, recursive=False):
        self.calls.append(('play_folder', folder))
        return True

    def get_folder_settings(self, folder):
        return {'resume': False, 'shuffle': False, 'loop': False, 'single': False, **self.options.get(folder, {})}

    def get_folder_status(self, folder):
        return dict(self.status.get(folder, {}))

    def get_second_swipe_action(self):
        return self.second_swipe_action

    def attach_external_folder(self, folder):
        self.attached = folder

    def store_folder_position(self, folder, position, save=True):
        self.status.setdefault(folder, {}).update(
            {'CURRENTFILENAME': position['file'], 'ELAPSED': position['elapsed']})


class FakeSpotify:
    def __init__(self):
        self.current_folder = None
        self.folder_position_listener = None
        self.played = []
        self.calls = []

    def set_active(self, active):
        pass

    def stop(self):
        self.calls.append('stop')

    def play_folder_uri(self, folder, uri, **kwargs):
        self.current_folder = folder
        self.played.append((folder, uri, kwargs))

    def __getattr__(self, name):
        if name in ('toggle', 'play', 'next', 'restart_folder', 'replay', 'replay_if_stopped'):
            return lambda: self.calls.append(name)
        raise AttributeError(name)


@pytest.fixture
def shelf(tmp_path, monkeypatch):
    monkeypatch.setattr(components.player, 'get_music_library_path', lambda: str(tmp_path))
    (tmp_path / 'Bibi').mkdir()
    (tmp_path / 'Bibi' / 'spotify.txt').write_text('spotify:album:bibi\n')
    (tmp_path / 'Lieder').mkdir()
    (tmp_path / 'Lieder' / '01.mp3').touch()
    (tmp_path / 'Kaputt').mkdir()
    (tmp_path / 'Kaputt' / 'spotify.txt').write_text('no link\n')
    return tmp_path


@pytest.fixture
def players(shelf):
    local = FakeFolderBackend()
    spotify = FakeSpotify()
    coordinator = PlayerCoordinator()
    coordinator.register_backend('mpd', local)
    coordinator.register_backend('spotify', spotify)
    return coordinator, local, spotify


def test_spotify_folder_card_plays_on_spotify(players):
    coordinator, local, spotify = players

    assert coordinator.play_card('Bibi', recursive=True) is True

    assert coordinator.get_active_backend() == 'spotify'
    assert spotify.played == [('Bibi', 'spotify:album:bibi',
                               {'shuffle': False, 'loop': False, 'single': False, 'resume': None})]
    assert local.attached == 'Bibi'
    assert ('play_folder', 'Bibi') not in local.calls


def test_local_folder_card_plays_on_mpd(players):
    coordinator, local, spotify = players
    coordinator.play_card('Lieder')
    assert ('play_folder', 'Lieder') in local.calls
    assert spotify.played == []


def test_folder_options_and_resume_apply_to_spotify_folders(players):
    coordinator, local, spotify = players
    local.options['Bibi'] = {'resume': True, 'shuffle': True, 'loop': True}
    local.status['Bibi'] = {'CURRENTFILENAME': 'spotify:track:t2', 'ELAPSED': '42.5'}

    coordinator.play_folder('Bibi')

    assert spotify.played[0][2] == {'shuffle': True, 'loop': True, 'single': False,
                                    'resume': ('spotify:track:t2', 42.5)}


def test_resume_ignores_local_positions(players):
    coordinator, local, spotify = players
    local.options['Bibi'] = {'resume': True}
    local.status['Bibi'] = {'CURRENTFILENAME': 'Bibi/01.mp3', 'ELAPSED': '42.5'}
    coordinator.play_folder('Bibi')
    assert spotify.played[0][2]['resume'] is None


def test_second_swipe_on_spotify_folder(players):
    coordinator, local, spotify = players
    coordinator.play_card('Bibi')

    coordinator.play_card('Bibi')

    assert spotify.calls == ['toggle']
    assert len(spotify.played) == 1


@pytest.mark.parametrize('action, call', [('skip', 'next'), ('rewind', 'restart_folder'), ('play', 'play')])
def test_second_swipe_actions_on_spotify_folder(players, action, call):
    coordinator, local, spotify = players
    local.second_swipe_action = action
    coordinator.play_card('Bibi')
    coordinator.play_card('Bibi')
    assert spotify.calls == [call]


def test_second_swipe_nothing_ignores_the_card(players):
    coordinator, local, spotify = players
    local.second_swipe_action = 'nothing'
    coordinator.play_card('Bibi')
    assert coordinator.play_card('Bibi') is True
    assert spotify.calls == []
    assert len(spotify.played) == 1


def test_second_swipe_none_starts_the_folder_again(players):
    coordinator, local, spotify = players
    local.second_swipe_action = 'none'
    coordinator.play_card('Bibi')
    coordinator.play_card('Bibi')
    assert len(spotify.played) == 2


def test_card_after_other_player_is_a_first_swipe(players):
    coordinator, local, spotify = players
    coordinator.play_card('Bibi')
    coordinator.play_card('Lieder')
    assert coordinator.get_active_backend() == 'mpd'
    coordinator.play_card('Bibi')
    assert len(spotify.played) == 2
    assert spotify.calls == ['stop']


def test_folder_web_app_play_is_never_a_second_swipe(players):
    coordinator, local, spotify = players
    coordinator.play_folder('Bibi')
    coordinator.play_folder('Bibi')
    assert len(spotify.played) == 2
    assert spotify.calls == []


def test_invalid_spotify_folder_plays_nothing(players):
    coordinator, local, spotify = players
    assert coordinator.play_card('Kaputt') is False
    assert spotify.played == []
    assert ('play_folder', 'Kaputt') not in local.calls


def test_spotify_folder_without_spotify_backend(shelf):
    local = FakeFolderBackend()
    coordinator = PlayerCoordinator()
    coordinator.register_backend('mpd', local)
    assert coordinator.play_card('Bibi') is False
    assert ('play_folder', 'Bibi') not in local.calls


def test_default_backend_hands_spotify_folders_over(players):
    # Next, previous and random folder run in the folder backend and must reach Spotify folders as well
    coordinator, local, spotify = players
    assert local.external_folder_player('Bibi') is True
    assert spotify.played[0][0] == 'Bibi'
    assert local.external_folder_player('Lieder') is None


def test_position_listener_stores_in_default_backend(players):
    coordinator, local, spotify = players
    coordinator.play_card('Bibi')
    spotify.folder_position_listener('Bibi', {'file': 'spotify:track:t1', 'elapsed': '3.0', 'state': 'play'}, True)
    assert local.status['Bibi'] == {'CURRENTFILENAME': 'spotify:track:t1', 'ELAPSED': '3.0'}


# ---------------------------------------------------------------------------
# MPD backend: status of external folders
# ---------------------------------------------------------------------------


class StatusFile(dict):
    saves = 0

    def save_to_json(self):
        self.saves += 1


@pytest.fixture
def mpd_backend(shelf, monkeypatch):
    monkeypatch.setattr(publishing, 'get_publisher', Mock(return_value=Mock()))
    player = PlayerMPD.__new__(PlayerMPD)
    player.mpd_lock = nullcontext()
    player.mpd_client = Mock()
    player.music_player_status = StatusFile({'player_status': {'last_played_folder': ''}, 'audio_folder_status': {}})
    player.current_folder_status = {}
    player.mpd_status = {}
    player.external_folder_player = None
    return player


def test_mpd_stores_external_folder_position(mpd_backend):
    mpd_backend.store_folder_position('Bibi', {'file': 'spotify:track:t1', 'elapsed': '12.0', 'state': 'pause'}, True)
    mpd_backend.store_folder_position('Bibi', {'file': 'spotify:track:t1', 'elapsed': '13.0', 'state': 'pause'}, False)
    status = mpd_backend.get_folder_status('Bibi')
    assert status['CURRENTFILENAME'] == 'spotify:track:t1'
    assert status['ELAPSED'] == '13.0'
    assert mpd_backend.music_player_status.saves == 1


def test_mpd_attach_external_folder(mpd_backend):
    mpd_backend.current_folder_status = mpd_backend.music_player_status['audio_folder_status'].setdefault('Lieder', {})
    mpd_backend.attach_external_folder('Bibi')
    assert mpd_backend.music_player_status['player_status']['last_played_folder'] == 'Bibi'
    # The MPD status poll must no longer write into the folder that played before
    mpd_backend.current_folder_status['CURRENTFILENAME'] = 'x'
    assert mpd_backend.music_player_status['audio_folder_status']['Lieder'] == {}


def test_mpd_play_folder_hands_over(mpd_backend):
    mpd_backend.external_folder_player = Mock(side_effect=lambda folder: True if folder == 'Bibi' else None)
    assert mpd_backend.play_folder('Bibi') is True
    mpd_backend.mpd_client.clear.assert_not_called()


def test_mpd_random_folder_includes_spotify_folders(mpd_backend):
    assert 'Bibi' in mpd_backend._playable_folders()


# ---------------------------------------------------------------------------
# Spotify backend: playing a folder
# ---------------------------------------------------------------------------


class FakeTimer:
    def __init__(self, name, interval, callback):
        self.timer_thread = None

    def start(self):
        pass

    def close(self):
        pass


class FakeApi:
    def __init__(self):
        self.calls = []
        self.playback = None
        self.play_errors = []

    def get(self, path, params=None):
        self.calls.append(('GET', path, params, None))
        if path == '/me/player/devices':
            return {'devices': [{'id': 'device-id', 'name': 'Phoniebox', 'is_active': True}]}
        if path == '/me/player':
            return self.playback
        raise AssertionError(path)

    def put(self, path, params=None, json_body=None):
        self.calls.append(('PUT', path, params, json_body))
        if path == '/me/player/play' and self.play_errors:
            raise self.play_errors.pop(0)

    def post(self, path, params=None, json_body=None):
        self.calls.append(('POST', path, params, json_body))

    def puts(self, path):
        return [call for call in self.calls if call[0] == 'PUT' and call[1] == path]


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def spotify(monkeypatch):
    monkeypatch.setattr(spotify_backend.multitimer, 'GenericEndlessTimerClass', FakeTimer)
    monkeypatch.setattr(publishing, 'get_publisher', Mock(return_value=Mock()))
    api = FakeApi()
    service = SimpleNamespace(api=api, catalog=SimpleNamespace(), device_name='Phoniebox',
                              oauth=SimpleNamespace(connected=True))
    clock = Clock()
    player = SpotifyPlayer(service, clock=clock)
    player._active = True
    reports = []
    player.folder_position_listener = lambda folder, position, save: reports.append((folder, position, save))
    return SimpleNamespace(player=player, api=api, reports=reports, clock=clock)


def playback(track='spotify:track:t2', progress_ms=5000, playing=True, context='spotify:album:bibi'):
    return {'device': {'id': 'device-id', 'name': 'Phoniebox'}, 'is_playing': playing,
            'progress_ms': progress_ms, 'context': {'uri': context} if context else None,
            'item': {'uri': track, 'name': 'Song', 'duration_ms': 100000}}


def test_folder_plays_context_with_modes(spotify):
    spotify.player.play_folder_uri('Bibi', 'spotify:album:bibi', shuffle=True, loop=True)

    assert spotify.api.puts('/me/player/play') == [
        ('PUT', '/me/player/play', {'device_id': 'device-id'}, {'context_uri': 'spotify:album:bibi'})]
    assert spotify.api.puts('/me/player/shuffle')[0][2]['state'] == 'true'
    assert spotify.api.puts('/me/player/repeat')[0][2]['state'] == 'context'
    assert spotify.player.current_folder == 'Bibi'


def test_folder_single_repeats_the_track(spotify):
    spotify.player.play_folder_uri('Bibi', 'spotify:album:bibi', loop=True, single=True)
    assert spotify.api.puts('/me/player/repeat')[0][2]['state'] == 'track'


def test_folder_resumes_at_track_and_position(spotify):
    spotify.player.play_folder_uri('Bibi', 'spotify:album:bibi', resume=('spotify:track:t2', 42.5))
    body = spotify.api.puts('/me/player/play')[0][3]
    assert body == {'context_uri': 'spotify:album:bibi', 'offset': {'uri': 'spotify:track:t2'}, 'position_ms': 42500}


def test_artist_folder_cannot_resume_at_a_track(spotify):
    spotify.player.play_folder_uri('Bibi', 'spotify:artist:a', resume=('spotify:track:t2', 42.5))
    assert spotify.api.puts('/me/player/play')[0][3] == {'context_uri': 'spotify:artist:a'}


def test_resume_falls_back_to_the_beginning(spotify):
    spotify.api.play_errors = [SpotifyError('Not found', status=404)]
    spotify.player.play_folder_uri('Bibi', 'spotify:album:bibi', resume=('spotify:track:gone', 10))
    bodies = [call[3] for call in spotify.api.puts('/me/player/play')]
    assert bodies[-1] == {'context_uri': 'spotify:album:bibi'}


def test_position_is_reported_and_saved_on_changes(spotify):
    spotify.player.play_folder_uri('Bibi', 'spotify:album:bibi')
    spotify.api.playback = playback(progress_ms=5000)
    spotify.reports.clear()

    spotify.player._poll_status()
    spotify.api.playback = playback(progress_ms=6000)
    spotify.player._poll_status()
    spotify.clock.now += 31
    spotify.api.playback = playback(progress_ms=37000)
    spotify.player._poll_status()
    spotify.api.playback = playback(progress_ms=37000, playing=False)
    spotify.player._poll_status()

    assert [(position['elapsed'], position['state'], save) for _, position, save in spotify.reports] == [
        ('5.0', 'play', True), ('6.0', 'play', False), ('37.0', 'play', True), ('37.0', 'pause', True)]
    assert all(folder == 'Bibi' for folder, _, _ in spotify.reports)


def test_stop_saves_the_position(spotify):
    spotify.player.play_folder_uri('Bibi', 'spotify:album:bibi')
    spotify.api.playback = playback(progress_ms=8000)
    spotify.player._poll_status()
    spotify.reports.clear()
    spotify.api.playback = playback(progress_ms=9000)

    spotify.player.stop()

    assert spotify.reports == [('Bibi', {'file': 'spotify:track:t2', 'elapsed': '9.0', 'state': 'play'}, True)]


def test_other_content_from_spotify_app_detaches_the_folder(spotify):
    spotify.player.play_folder_uri('Bibi', 'spotify:album:bibi')
    spotify.api.playback = playback(context='spotify:playlist:other')
    spotify.reports.clear()

    spotify.player._poll_status()

    assert spotify.player.current_folder is None
    assert spotify.reports == []


def test_album_card_detaches_the_folder(spotify, monkeypatch):
    spotify.player.play_folder_uri('Bibi', 'spotify:album:bibi')
    spotify.player.play_album('A', 'B', 'spotify:album:other')
    assert spotify.player.current_folder is None


def test_failed_start_does_not_count_as_playing(spotify):
    spotify.api.play_errors = [SpotifyError('Device not available', status=404)]
    with pytest.raises(SpotifyError):
        spotify.player.play_folder_uri('Bibi', 'spotify:album:bibi')
    assert spotify.player.current_folder is None


def test_folder_outside_the_library_is_not_read(players, shelf):
    coordinator, local, spotify = players
    (shelf.parent / 'outside').mkdir(exist_ok=True)
    (shelf.parent / 'outside' / 'spotify.txt').write_text('spotify:album:evil\n')
    coordinator.play_folder('../outside')
    assert spotify.played == []


def test_restart_folder_starts_without_offset(spotify):
    spotify.player.play_folder_uri('Bibi', 'spotify:album:bibi', resume=('spotify:track:t2', 42.5))
    spotify.player.restart_folder()
    assert spotify.api.puts('/me/player/play')[-1][3] == {'context_uri': 'spotify:album:bibi'}
