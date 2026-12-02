import logging
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, sentinel

import mpd
import pytest

import components.player
import jukebox.publishing as publishing

from components.player.backends.mpd import PlayerMPD


def mpd_backend():
    return PlayerMPD.__new__(PlayerMPD)


@pytest.mark.parametrize(
    ('pos', 'expected_args'),
    [
        (None, ()),
        # Position 0 must reach mpd instead of being mistaken for an omitted argument
        (0, (0,)),
        (3, (3,)),
        # RPC arguments arrive from JSON and from YAML card configurations
        ('3', (3,)),
    ],
)
def test_play_starts_at_the_requested_playlist_position(pos, expected_args):
    backend = mpd_backend()
    backend.mpd_lock = nullcontext()
    play = Mock()
    backend.mpd_client = SimpleNamespace(play=play)

    backend.play(pos)

    play.assert_called_once_with(*expected_args)


def test_play_reports_a_position_outside_the_playlist():
    backend = mpd_backend()
    backend.mpd_lock = nullcontext()
    backend.mpd_client = SimpleNamespace(
        play=Mock(side_effect=mpd.base.CommandError('Bad song index')),
    )

    with pytest.raises(mpd.base.CommandError):
        backend.play(99)


def test_library_source_describes_local_views():
    source = mpd_backend().library_source()

    assert source == {
        'id': 'mpd',
        'label': 'Local',
        'views': [
            {
                'id': 'albums',
                'label': 'Albums',
                'kind': 'items',
                'content_types': ['album'],
            },
            {
                'id': 'folders',
                'label': 'Folders',
                'kind': 'folders',
                'content_types': [],
            },
        ],
    }


def test_album_catalog_adds_provider_metadata():
    backend = mpd_backend()
    backend.mpd_lock = nullcontext()
    backend.mpd_client = SimpleNamespace(list=sentinel.list)
    backend.mpd_retry_with_mutex = Mock(return_value=[
        {'albumartist': 'Reader', 'album': 'Stories'},
    ])

    assert backend.list_library_items(['album']) == [{
        'albumartist': 'Reader',
        'album': 'Stories',
        'provider': 'mpd',
        'content_uri': None,
        'cover_url': None,
        'content_type': 'album',
    }]
    assert backend.list_library_items(['playlist']) == []


class FakeMpdClient:
    """Returns queued (status, currentsong) answers. An Exception instance in the queue is raised instead."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self._current = None

    def status(self):
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        self._current = answer[1]
        return dict(answer[0])

    def currentsong(self):
        return dict(self._current)


def polling_backend(monkeypatch, *answers, active=True):
    publisher = Mock()
    monkeypatch.setattr(publishing, 'get_publisher', Mock(return_value=publisher))
    backend = mpd_backend()
    backend.mpd_lock = nullcontext()
    backend.mpd_client = FakeMpdClient(*answers)
    backend.mpd_status = {}
    backend._published_status = None
    backend._mpd_poll_ok = True
    backend._saved_state = None
    backend._status_saved_at = 0.0
    backend.current_folder_status = {}
    backend.music_player_status = SavingDict({'player_status': {}})
    backend._active = active
    return backend, publisher


class SavingDict(dict):
    def __init__(self, *args):
        super().__init__(*args)
        self.saves = 0

    def save_to_json(self):
        self.saves += 1


PLAYING = ({'state': 'play', 'song': '0', 'elapsed': '1.0', 'playlistlength': '2', 'volume': '50'},
           {'file': 'a.mp3', 'pos': '0'})


def test_inactive_backend_does_not_publish_status(monkeypatch):
    backend, publisher = polling_backend(
        monkeypatch, ({'state': 'stop'}, {}), ({'state': 'stop'}, {}), ({'state': 'pause'}, {}), active=False)

    backend._mpd_status_poll()
    publisher.send.assert_not_called()

    backend.set_active(True)
    publisher.send.assert_called_once_with('playerstatus', {'state': 'stop', 'provider': 'mpd'})

    publisher.reset_mock()
    backend._mpd_status_poll()
    publisher.send.assert_not_called()

    backend._mpd_status_poll()
    publisher.send.assert_called_once_with('playerstatus', {'state': 'pause', 'provider': 'mpd'})


def test_unchanged_status_is_published_once(monkeypatch):
    backend, publisher = polling_backend(monkeypatch, PLAYING, PLAYING, PLAYING)

    for _ in range(3):
        backend._mpd_status_poll()

    publisher.send.assert_called_once()
    topic, status = publisher.send.call_args.args
    assert topic == 'playerstatus'
    assert status['state'] == 'play'
    assert 'volume' not in status


def test_poll_survives_mpd_errors_and_logs_once(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger='jb.PlayerMPD')
    stopped = ({'state': 'stop'}, {})
    backend, publisher = polling_backend(
        monkeypatch, PLAYING, ConnectionError('lost'), ConnectionError('lost'), stopped)

    backend._mpd_status_poll()
    backend._mpd_status_poll()
    backend._mpd_status_poll()

    # The last known status is kept while MPD is unreachable
    assert backend.mpd_status['state'] == 'play'
    assert len([r for r in caplog.records if r.levelname == 'ERROR']) == 1

    backend._mpd_status_poll()

    assert backend.mpd_status['state'] == 'stop'
    assert publisher.send.call_count == 2
    assert 'works again' in caplog.text


def test_poll_never_raises(monkeypatch):
    backend, publisher = polling_backend(monkeypatch, PLAYING)
    publisher.send.side_effect = RuntimeError('publisher broken')

    backend._mpd_status_poll()


def test_returned_status_is_not_mutated_by_later_polls(monkeypatch):
    paused = ({'state': 'pause', 'song': '0', 'elapsed': '1.0', 'playlistlength': '2'}, {'file': 'a.mp3', 'pos': '0'})
    backend, _ = polling_backend(monkeypatch, PLAYING, paused)

    backend._mpd_status_poll()
    snapshot = backend.playerstatus()
    backend._mpd_status_poll()

    assert snapshot['state'] == 'play'
    assert backend.playerstatus()['state'] == 'pause'


def test_last_position_is_kept_after_playlist_end(monkeypatch):
    ended = ({'state': 'stop', 'playlistlength': '2'}, {})
    backend, _ = polling_backend(monkeypatch, PLAYING, ended)

    backend._mpd_status_poll()
    backend._mpd_status_poll()

    assert backend.mpd_status['state'] == 'stop'
    assert backend.mpd_status['pos'] == '0'


def folder_backend(monkeypatch, library):
    import components.player
    monkeypatch.setattr(components.player, 'get_music_library_path', lambda: str(library))
    backend = mpd_backend()
    backend.mpd_lock = nullcontext()
    backend.mpd_client = Mock()
    backend.music_player_status = {'player_status': {}, 'audio_folder_status': {}}
    return backend


def test_play_folder_keeps_queue_when_folder_has_nothing_to_play(monkeypatch, tmp_path):
    (tmp_path / 'Empty').mkdir()
    backend = folder_backend(monkeypatch, tmp_path)

    backend.play_folder('Empty')
    backend.play_folder('Missing')

    backend.mpd_client.clear.assert_not_called()
    backend.mpd_client.play.assert_not_called()


def test_play_folder_replaces_queue_and_plays(monkeypatch, tmp_path):
    (tmp_path / 'Stories').mkdir()
    (tmp_path / 'Stories' / '01.mp3').touch()
    backend = folder_backend(monkeypatch, tmp_path)

    backend.play_folder('Stories')

    backend.mpd_client.clear.assert_called_once()
    backend.mpd_client.addid.assert_called_once_with(str(tmp_path / 'Stories' / '01.mp3'))
    backend.mpd_client.play.assert_called_once()
    assert backend.music_player_status['player_status']['last_played_folder'] == 'Stories'


def test_status_is_saved_on_state_changes_and_periodically_while_playing(monkeypatch):
    import components.player.backends.mpd as mpd_module
    clock = Mock(return_value=100.0)
    monkeypatch.setattr(mpd_module.time, 'monotonic', clock)
    paused = ({'state': 'pause', 'song': '0', 'elapsed': '9.0', 'playlistlength': '2'}, {'file': 'a.mp3', 'pos': '0'})
    backend, _ = polling_backend(monkeypatch, PLAYING, PLAYING, PLAYING, paused, paused)
    saves = backend.music_player_status

    backend._mpd_status_poll()
    assert saves.saves == 1

    clock.return_value = 110.0
    backend._mpd_status_poll()
    assert saves.saves == 1

    clock.return_value = 100.0 + backend.STATUS_SAVE_INTERVAL
    backend._mpd_status_poll()
    assert saves.saves == 2

    backend._mpd_status_poll()
    assert saves.saves == 3

    clock.return_value = 1000.0
    backend._mpd_status_poll()
    assert saves.saves == 3


def test_get_single_coverart_keys_the_cache_on_the_library_relative_path(monkeypatch):
    monkeypatch.setattr(components.player, 'get_music_library_path', lambda: '/home/pi/audiofolders')
    backend = mpd_backend()
    backend.coverart_cache_manager = Mock()
    song_url = 'Das Neinhorn/1-01 Kapitel 1.mp3'

    backend.get_single_coverart(song_url)

    backend.coverart_cache_manager.get_cache_filename.assert_called_once_with(
        Path('/home/pi/audiofolders', song_url),
        song_url,
    )


class FakeConnection:
    def __init__(self):
        self.connects = 0
        self.disconnects = 0

    def connect(self, host, port):
        self.connects += 1

    def disconnect(self):
        self.disconnects += 1


@pytest.mark.parametrize('error, reconnects', [
    (mpd.base.ConnectionError('lost'), True),
    (TimeoutError('no answer'), True),
    (mpd.base.CommandError('bad song position'), False),
])
def test_mpd_lock_reconnects_after_connection_errors_only(error, reconnects):
    from components.player.backends.mpd import MpdLock
    client = FakeConnection()
    lock = MpdLock(client, 'localhost', 6600)

    with pytest.raises(type(error)):
        with lock:
            raise error

    assert client.disconnects == (1 if reconnects else 0)
    assert not lock._lock._is_owned()


def test_retry_with_mutex_logs_and_reconnects_on_timeout():
    from components.player.backends.mpd import MpdLock
    client = FakeConnection()
    backend = mpd_backend()
    backend.mpd_lock = MpdLock(client, 'localhost', 6600)

    assert backend.mpd_retry_with_mutex(Mock(side_effect=TimeoutError('no answer'))) is None
    assert client.disconnects == 1
