"""Folder options (resume, shuffle, loop, single as in folder.conf of Version 2) and second swipe in the MPD backend"""
from contextlib import nullcontext
from unittest.mock import Mock

import mpd
import pytest

import components.player
import components.player.backends.mpd as mpd_module
import jukebox.publishing as publishing
from components.player.backends.mpd import PlayerMPD


class StatusFile(dict):
    def __init__(self, *args):
        super().__init__(*args)
        self.saves = 0

    def save_to_json(self):
        self.saves += 1


@pytest.fixture
def library(tmp_path, monkeypatch):
    monkeypatch.setattr(components.player, 'get_music_library_path', lambda: str(tmp_path))
    folder = tmp_path / 'Stories'
    folder.mkdir()
    for name in ('01.mp3', '02.mp3', '03.mp3'):
        (folder / name).touch()
    return tmp_path


@pytest.fixture
def backend(library, monkeypatch):
    monkeypatch.setattr(publishing, 'get_publisher', Mock(return_value=Mock()))
    player = PlayerMPD.__new__(PlayerMPD)
    player.mpd_lock = nullcontext()
    player.mpd_client = Mock()
    player.music_player_status = StatusFile({'player_status': {'last_played_folder': ''}, 'audio_folder_status': {}})
    player.current_folder_status = {}
    player.mpd_status = {}
    player._published_status = None
    player._mpd_poll_ok = True
    player._saved_state = None
    player._status_saved_at = 0.0
    player._active = False
    player.second_swipe_action = None
    return player


def poll(player, status, current_song):
    player.mpd_client.status.return_value = dict(status)
    player.mpd_client.currentsong.return_value = dict(current_song)
    player._mpd_status_poll()


def folder_status(player, folder='Stories'):
    return player.music_player_status['audio_folder_status'][folder]


def test_folder_without_options_plays_from_start_with_all_modes_off(backend):
    backend.play_folder('Stories')

    backend.mpd_client.random.assert_called_once_with(0)
    backend.mpd_client.repeat.assert_called_once_with(0)
    backend.mpd_client.single.assert_called_once_with(0)
    backend.mpd_client.play.assert_called_once_with()
    backend.mpd_client.seek.assert_not_called()


def test_folder_options_are_applied_when_the_folder_starts(backend):
    backend.music_player_status['audio_folder_status']['Stories'] = {
        'SHUFFLE': 'ON', 'LOOP': 'ON', 'SINGLE': 'OFF', 'RESUME': 'OFF'}

    backend.play_folder('Stories')

    backend.mpd_client.random.assert_called_once_with(1)
    backend.mpd_client.repeat.assert_called_once_with(1)
    backend.mpd_client.single.assert_called_once_with(0)


def test_resume_continues_at_stored_song_and_position(backend, library):
    # Version 2 stores the file name relative to the music library
    backend.music_player_status['audio_folder_status']['Stories'] = {
        'RESUME': 'ON', 'CURRENTFILENAME': 'Stories/02.mp3', 'ELAPSED': '42.5'}

    backend.play_folder('Stories')

    backend.mpd_client.seek.assert_called_once_with(1, 42.5)
    backend.mpd_client.play.assert_not_called()


def test_resume_starts_at_beginning_if_stored_song_is_gone(backend):
    backend.music_player_status['audio_folder_status']['Stories'] = {
        'RESUME': 'ON', 'CURRENTFILENAME': 'Stories/99.mp3', 'ELAPSED': '42.5'}

    backend.play_folder('Stories')

    backend.mpd_client.seek.assert_not_called()
    backend.mpd_client.play.assert_called_once_with()


def test_resume_plays_song_from_start_if_seek_fails(backend):
    backend.music_player_status['audio_folder_status']['Stories'] = {
        'RESUME': 'ON', 'CURRENTFILENAME': 'Stories/03.mp3', 'ELAPSED': '7'}
    backend.mpd_client.seek.side_effect = mpd.base.CommandError('cannot seek')

    backend.play_folder('Stories')

    backend.mpd_client.play.assert_called_once_with(2)


def test_without_resume_the_stored_position_is_ignored(backend):
    backend.music_player_status['audio_folder_status']['Stories'] = {
        'RESUME': 'OFF', 'CURRENTFILENAME': 'Stories/02.mp3', 'ELAPSED': '42.5'}

    backend.play_folder('Stories')

    backend.mpd_client.seek.assert_not_called()
    backend.mpd_client.play.assert_called_once_with()


def test_polling_stores_position_and_keeps_options(backend):
    backend.music_player_status['audio_folder_status']['Stories'] = {'RESUME': 'ON', 'SHUFFLE': 'ON'}
    backend.play_folder('Stories')

    poll(backend, {'state': 'play', 'song': '1', 'elapsed': '12.3'}, {'file': 'Stories/02.mp3', 'pos': '1'})

    assert folder_status(backend) == {
        'RESUME': 'ON', 'SHUFFLE': 'ON', 'CURRENTFILENAME': 'Stories/02.mp3', 'CURRENTSONGPOS': '1',
        'ELAPSED': '12.3', 'PLAYSTATUS': 'play'}
    assert backend.music_player_status.saves == 1


def test_finished_folder_resumes_from_the_beginning(backend):
    backend.music_player_status['audio_folder_status']['Stories'] = {'RESUME': 'ON'}
    backend.play_folder('Stories')
    poll(backend, {'state': 'play', 'song': '2', 'elapsed': '100.0'}, {'file': 'Stories/03.mp3', 'pos': '2'})

    # End of the queue: MPD stops and reports no current song
    poll(backend, {'state': 'stop'}, {})

    assert folder_status(backend)['CURRENTFILENAME'] == ''
    assert folder_status(backend)['ELAPSED'] == '0.0'
    backend.mpd_client.reset_mock()
    backend.play_folder('Stories')
    backend.mpd_client.seek.assert_not_called()
    backend.mpd_client.play.assert_called_once_with()


def test_stop_by_user_keeps_the_song(backend):
    backend.play_folder('Stories')
    poll(backend, {'state': 'play', 'song': '1', 'elapsed': '5.0'}, {'file': 'Stories/02.mp3', 'pos': '1'})

    poll(backend, {'state': 'stop', 'song': '1'}, {'file': 'Stories/02.mp3', 'pos': '1'})

    # The position is kept for resume, as in Version 2 (MPD reports no elapsed time when stopped)
    assert folder_status(backend)['CURRENTFILENAME'] == 'Stories/02.mp3'
    assert folder_status(backend)['ELAPSED'] == '5.0'
    assert folder_status(backend)['PLAYSTATUS'] == 'stop'


def test_stopped_on_another_song_starts_it_at_the_beginning(backend):
    backend.play_folder('Stories')
    poll(backend, {'state': 'play', 'song': '1', 'elapsed': '5.0'}, {'file': 'Stories/02.mp3', 'pos': '1'})

    poll(backend, {'state': 'stop', 'song': '2'}, {'file': 'Stories/03.mp3', 'pos': '2'})

    assert folder_status(backend)['CURRENTFILENAME'] == 'Stories/03.mp3'
    assert folder_status(backend)['ELAPSED'] == '0.0'


def test_album_does_not_overwrite_the_folder_status(backend):
    backend.mpd_retry_with_mutex = Mock()
    backend.play_folder('Stories')
    poll(backend, {'state': 'play', 'song': '1', 'elapsed': '5.0'}, {'file': 'Stories/02.mp3', 'pos': '1'})

    backend.play_album('Reader', 'Album')
    poll(backend, {'state': 'play', 'song': '0', 'elapsed': '1.0'}, {'file': 'Album/01.mp3', 'pos': '0'})

    assert folder_status(backend)['CURRENTFILENAME'] == 'Stories/02.mp3'
    assert backend.music_player_status['player_status']['last_played_folder'] == ''


def test_set_folder_settings_stores_v2_values_and_applies_to_playing_folder(backend):
    backend.play_folder('Stories')
    backend.mpd_client.reset_mock()

    options = backend.set_folder_settings('Stories', shuffle=True, loop='ON', single='false')

    assert options == {'resume': False, 'shuffle': True, 'loop': True, 'single': False}
    assert folder_status(backend) == {'SHUFFLE': 'ON', 'LOOP': 'ON', 'SINGLE': 'OFF'}
    backend.mpd_client.random.assert_called_once_with(1)
    backend.mpd_client.repeat.assert_called_once_with(1)
    assert backend.music_player_status.saves == 1
    assert backend.get_folder_settings('Stories') == options


def test_set_folder_settings_of_other_folder_does_not_touch_playback(backend):
    backend.play_folder('Stories')
    backend.mpd_client.reset_mock()

    backend.set_folder_settings('Other', resume=True)

    backend.mpd_client.random.assert_not_called()
    assert backend.get_folder_settings('Other')['resume'] is True
    assert backend.get_folder_settings('Unknown') == {
        'resume': False, 'shuffle': False, 'loop': False, 'single': False}


def test_set_folder_settings_rejects_unclear_values(backend):
    with pytest.raises(ValueError):
        backend.set_folder_settings('Stories', resume='maybe')
    assert 'Stories' not in backend.music_player_status['audio_folder_status']


# Second swipe

def test_second_swipe_only_while_the_folder_is_loaded(backend):
    backend.second_swipe_action = Mock()
    assert backend.is_second_swipe('Stories') is False

    backend.play_folder('Stories')
    poll(backend, {'state': 'play', 'song': '0', 'elapsed': '1.0'}, {'file': 'Stories/01.mp3', 'pos': '0'})
    assert backend.is_second_swipe('Stories') is True
    assert backend.is_second_swipe('Other') is False

    # Paused by card removal: still the same folder
    poll(backend, {'state': 'pause', 'song': '0', 'elapsed': '2.0'}, {'file': 'Stories/01.mp3', 'pos': '0'})
    assert backend.is_second_swipe('Stories') is True


def test_finished_folder_is_a_first_swipe(backend):
    backend.second_swipe_action = Mock()
    backend.play_folder('Stories')
    poll(backend, {'state': 'play', 'song': '2', 'elapsed': '1.0'}, {'file': 'Stories/03.mp3', 'pos': '2'})
    poll(backend, {'state': 'stop'}, {})

    assert backend.is_second_swipe('Stories') is False


def test_album_or_single_song_ends_second_swipe(backend):
    backend.second_swipe_action = Mock()
    backend.mpd_retry_with_mutex = Mock()
    backend.play_folder('Stories')
    backend.play_single('Stories/01.mp3')
    assert backend.is_second_swipe('Stories') is False

    backend.play_folder('Stories')
    backend.play_album('Reader', 'Album')
    assert backend.is_second_swipe('Stories') is False


def test_toggle_starts_playback_when_stopped(backend):
    backend.mpd_status = {'state': 'stop'}
    backend.toggle()
    backend.mpd_client.play.assert_called_once_with()
    backend.mpd_client.pause.assert_not_called()

    backend.mpd_status = {'state': 'play'}
    backend.toggle()
    backend.mpd_client.pause.assert_called_once_with()


@pytest.fixture
def config(monkeypatch):
    values = {'alias': 'toggle'}
    cfg = Mock()
    cfg.setndefault.side_effect = lambda *keys, value: values.setdefault(keys[-1], value)
    cfg.getn.side_effect = lambda *keys, default=None: values.get(keys[-1], default)
    cfg.setn.side_effect = lambda *keys, value: values.__setitem__(keys[-1], value)
    monkeypatch.setattr(mpd_module, 'cfg', cfg)
    return cfg


def swipe_actions(backend):
    backend.second_swipe_action_dict = {name: Mock(name=name) for name in
                                        ('toggle', 'play', 'skip', 'rewind', 'replay', 'replay_if_stopped')}
    backend.second_swipe_action_dict['nothing'] = lambda: None
    return backend.second_swipe_action_dict


def test_set_second_swipe_action_is_saved_and_used(backend, config):
    actions = swipe_actions(backend)
    backend.decode_2nd_swipe_option()
    assert backend.second_swipe_action is actions['toggle']

    assert backend.set_second_swipe_action('Skip') == 'skip'

    assert backend.get_second_swipe_action() == 'skip'
    assert backend.second_swipe_action is actions['skip']
    config.save.assert_called_once_with(only_if_changed=True)


def test_second_swipe_action_none_restarts_the_folder(backend, config):
    swipe_actions(backend)
    backend.play_folder('Stories')

    backend.set_second_swipe_action('none')

    assert backend.second_swipe_action is None
    assert backend.is_second_swipe('Stories') is False


@pytest.mark.parametrize('action', ['custom', 'pause', ''])
def test_set_second_swipe_action_rejects_unknown_actions(backend, config, action):
    swipe_actions(backend)

    with pytest.raises(ValueError):
        backend.set_second_swipe_action(action)
    config.save.assert_not_called()


# Next / previous folder

@pytest.fixture
def shelf(library):
    """Folders in a parent folder, one without anything to play, one hidden"""
    for name in ('b-Two', 'A-One', 'c-Empty', 'D-Four', '.hidden'):
        (library / 'Shelf' / name).mkdir(parents=True)
    for name in ('b-Two', 'A-One', 'D-Four', '.hidden'):
        (library / 'Shelf' / name / '01.mp3').touch()
    return library


def test_next_folder_plays_the_next_sibling_with_the_same_recursion(backend, shelf):
    backend.play_folder('Shelf/A-One', recursive=False)

    assert backend.play_next_folder() == 'Shelf/b-Two'
    assert backend.music_player_status['player_status']['last_played_folder'] == 'Shelf/b-Two'
    assert backend.music_player_status['player_status']['last_played_recursive'] is False


def test_next_folder_skips_folders_without_music_and_stops_at_the_end(backend, shelf):
    backend.play_folder('Shelf/b-Two')

    assert backend.play_next_folder() == 'Shelf/D-Four'
    backend.mpd_client.reset_mock()
    assert backend.play_next_folder() is None
    backend.mpd_client.clear.assert_not_called()
    assert backend.music_player_status['player_status']['last_played_folder'] == 'Shelf/D-Four'


def test_prev_folder_stops_at_the_first_folder(backend, shelf):
    backend.play_folder('Shelf/D-Four')

    assert backend.play_prev_folder() == 'Shelf/b-Two'
    assert backend.play_prev_folder() == 'Shelf/A-One'
    assert backend.play_prev_folder() is None


def test_without_a_playing_folder_next_starts_the_first_library_folder(backend, shelf):
    assert backend.play_prev_folder() is None

    # 'Shelf' sorts before 'Stories'; it has no music itself but is played recursively
    assert backend.play_next_folder() == 'Shelf'
    assert backend.music_player_status['player_status']['last_played_recursive'] is True


# Random folder / track (v2 CMDRANDFOLD, CMDRANDTRACK)

def test_random_folder_plays_another_playable_folder(backend, shelf, monkeypatch):
    monkeypatch.setattr(mpd_module.random, 'shuffle', lambda items: items.sort(key=str.casefold))
    backend.play_folder('Shelf/A-One')

    folder = backend.play_random_folder()

    # Empty and hidden folders are never chosen, the current folder is skipped
    assert folder == 'Shelf/b-Two'
    assert backend._playable_folders() == ['Shelf/A-One', 'Shelf/b-Two', 'Shelf/D-Four', 'Stories']


def test_random_track_jumps_to_another_position(backend, monkeypatch):
    backend.mpd_client.status.return_value = {'playlistlength': '3'}
    backend.mpd_status = {'song': '1'}
    monkeypatch.setattr(mpd_module.random, 'choice', lambda choices: choices[-1])

    assert backend.play_random_track() == 2
    backend.mpd_client.play.assert_called_once_with(2)


def test_random_track_with_empty_playlist_does_nothing(backend):
    backend.mpd_client.status.return_value = {'playlistlength': '0'}

    assert backend.play_random_track() is None
    backend.mpd_client.play.assert_not_called()
