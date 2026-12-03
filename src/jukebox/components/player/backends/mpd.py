# -*- coding: utf-8 -*-
"""
Package for interfacing with the MPD Music Player Daemon

Status information in three topics
1) Player Status: published only on change
  This is a subset of the MPD status (and not the full MPD status) ??
  - folder
  - song
  - volume (volume is published only via player status, and not separatly to avoid too many Threads)
  - ...
2) Elapsed time: published every 250 ms, unless constant
  - elapsed
3) Folder Config: published only on change
   This belongs to the folder being played
   Publish:
   - random, resume, single, loop
   On save store this information:
   Contains the information for resume functionality of each folder
   - random, resume, single, loop
   - if resume:
     - current song, elapsed
   - what is PLAYSTATUS for?
   When to save
   - on stop
   Angstsave:
   - on pause (only if box get turned off without proper shutdown - else stop gets implicitly called)
   - on status change of random, resume, single, loop (for resume omit current status if currently playing- this has now meaning)
   Load checks:
   - if resume, but no song, elapsed -> log error and start from the beginning

Status storing:
  - Folder config for each folder (see above)
  - Information to restart last folder playback, which is:
    - last_folder -> folder_on_close
    - song, elapsed
    - random, resume, single, loop
    - if resume is enabled, after start we need to set last_played_folder, such that card swipe is detected as second swipe?!
      on the other hand: if resume is enabled, this is also saved to folder.config -> and that is checked by play card

Internal status
  - last played folder: Needed to detect second swipe


Saving {'player_status': {'last_played_folder': 'TraumfaengerStarkeLieder', 'CURRENTSONGPOS': '0', 'CURRENTFILENAME': 'TraumfaengerStarkeLieder/01.mp3'},
'audio_folder_status':
{'TraumfaengerStarkeLieder': {'ELAPSED': '1.0', 'CURRENTFILENAME': 'TraumfaengerStarkeLieder/01.mp3', 'CURRENTSONGPOS': '0', 'PLAYSTATUS': 'stop', 'RESUME': 'OFF', 'SHUFFLE': 'OFF', 'LOOP': 'OFF', 'SINGLE': 'OFF'},
'Giraffenaffen': {'ELAPSED': '1.0', 'CURRENTFILENAME': 'TraumfaengerStarkeLieder/01.mp3', 'CURRENTSONGPOS': '0', 'PLAYSTATUS': 'play', 'RESUME': 'OFF', 'SHUFFLE': 'OFF', 'LOOP': 'OFF', 'SINGLE': 'OFF'}}}

References:
https://github.com/Mic92/python-mpd2
https://python-mpd2.readthedocs.io/en/latest/topics/commands.html
https://mpd.readthedocs.io/en/latest/protocol.html

sudo -u mpd speaker-test -t wav -c 2
"""  # noqa: E501
# Warum ist "Second Swipe" im Player und nicht im RFID Reader?
# Second swipe ist abhängig vom Player State - nicht vom RFID state.
# Beispiel: RFID triggered Folder1, Web App triggered Folder2, RFID Folder1:
# Dann muss das 2. Mal Folder1 auch als "first swipe" gewertet werden.
# Wenn der RFID das basierend auf IDs macht, kann der nicht  unterscheiden und glaubt es ist 2. Swipe.
# Beispiel 2: Jemand hat RFID Reader (oder 1x RFID und 1x Barcode Scanner oder so) angeschlossen. Liest zuerst Karte mit
# Reader 1 und dann mit Reader 2: Reader 2 weiß nicht, was bei Reader 1 passiert ist und denkt es ist 1. swipe.
# Beispiel 3: RFID trigered Folder1, Playlist läuft durch und hat schon gestoppt, dann wird die Karte wieder vorgehalten.
# Dann muss das als 1. Swipe gewertet werden
# Beispiel 4: RFID triggered "Folder1", dann wird Karte "Volume Up" aufgelegt, dann wieder Karte "Folder1": Auch das ist
# aus Sicht ders Playbacks 2nd Swipe
# 2nd Swipe ist keine im Reader festgelegte Funktion extra fur den Player.
#
# In der aktuellen Implementierung weiß der Player (der second "swipe" dekodiert) überhaupt nichts vom RFID.
# Im Prinzip gibt es zwei "Play" Funktionen: (1) play always from start und (2) play with toggle action.
# Die Web App ruft immer (1) auf und die RFID immer (2). Jetzt kann man sogar für einige Karten sagen
# immer (1) - also kein Second Swipe und für andere (2).
# Sollte der Reader das Swcond swipe dekodieren, muss aber der Reader den Status des Player kennen.
# Das ist allerdings ein Problem. In Version 2 ist das nicht aufgefallen,
# weil alles uber File I/Os lief - Thread safe ist das nicht!
#
# Beispiel: Second swipe bei anderen Funktionen, hier: WiFi on/off.
# Was die Karte Action tut ist ein Toggle. Der Toggle hängt vom Wifi State ab, den der RFID Kartenleser nicht kennt.
# Den kann der Leser auch nicht tracken. Der State kann ja auch über die Web App oder Kommandozeile geändert werden.
# Toggle (und 2nd Swipe generell) ist immer vom Status des Zielsystems abhängig und kann damit nur vom Zielsystem geändert
# werden. Bei Wifi also braucht man 3 Funktionen: on / off / toggle. Toggle ist dann first swipe / second swipe

import os
import mpd
import threading
import logging
import time
import functools
import random
from pathlib import Path
import components.player
import jukebox.cfghandler
import jukebox.utils as utils
import jukebox.plugs as plugs
import jukebox.multitimer as multitimer
import jukebox.publishing as publishing
import jukebox.playlistgenerator as playlistgenerator
import jukebox.library as library

from jukebox.NvManager import nv_manager
from .coverart_cache_manager import CoverartCacheManager

logger = logging.getLogger('jb.PlayerMPD')
cfg = jukebox.cfghandler.get_handler('jukebox')

#: Playback options per folder. Names and values ('ON'/'OFF') are the same as in folder.conf of Version 2.
#: Folders without stored options play with all options off, as in Version 2.
FOLDER_OPTIONS = {'resume': 'RESUME', 'shuffle': 'SHUFFLE', 'loop': 'LOOP', 'single': 'SINGLE'}


def _as_on_off(value) -> str:
    """Convert a bool, 'ON'/'OFF', 'true'/'false' or 1/0 to the stored value 'ON' or 'OFF'"""
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ('on', 'true', '1', 'yes'):
            return 'ON'
        if text in ('off', 'false', '0', 'no'):
            return 'OFF'
        raise ValueError(f"Cannot interpret '{value}' as on or off")
    return 'ON' if value else 'OFF'


class MpdLock:
    def __init__(self, client: mpd.MPDClient, host: str, port: int):
        self._lock = threading.RLock()
        self.client = client
        self.host = host
        self.port = port

    def _try_connect(self):
        try:
            self.client.connect(self.host, self.port)
        except mpd.base.ConnectionError:
            pass

    def __enter__(self):
        self._lock.acquire()
        self._try_connect()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is not None and not issubclass(exc_type, mpd.base.CommandError):
            # After a timeout or connection error the connection may hold a partly read answer.
            # Reconnect on the next access instead of misreading stale data. MPD command errors
            # (e.g. a bad song position) leave the connection intact.
            try:
                self.client.disconnect()
            except Exception:
                pass
        self._lock.release()

    def acquire(self, blocking: bool = True, timeout: float = -1) -> bool:
        locked = self._lock.acquire(blocking, timeout)
        if locked:
            self._try_connect()
        return locked

    def release(self):
        self._lock.release()

    def locked(self):
        return self._lock.locked()


class PlayerMPD:
    """Interface to MPD Music Player Daemon"""

    def __init__(self):
        self.nvm = nv_manager()
        self.mpd_host = cfg.getn('playermpd', 'host')
        self.music_player_status = self.nvm.load(cfg.getn('playermpd', 'status_file'))

        self.second_swipe_action_dict = {'toggle': self.toggle,
                                         'play': self.play,
                                         'skip': self.next,
                                         'rewind': self.rewind,
                                         'replay': self.replay,
                                         'replay_if_stopped': self.replay_if_stopped,
                                         # Ignore the card while its folder is playing ('NOTHING' in Version 2)
                                         'nothing': lambda: None}
        self.second_swipe_action = None
        self.decode_2nd_swipe_option()

        self.end_of_playlist_next_action = utils.get_config_action(cfg,
                                                                   'playermpd',
                                                                   'end_of_playlist_next_action',
                                                                   'none',
                                                                   {'rewind': self.rewind,
                                                                    'stop': self.stop,
                                                                    'none': lambda: None},
                                                                   logger)
        self.stopped_prev_action = utils.get_config_action(cfg,
                                                           'playermpd',
                                                           'stopped_prev_action',
                                                           'prev',
                                                           {'rewind': self.rewind,
                                                            'prev': self._prev_in_stopped_state,
                                                            'none': lambda: None},
                                                           logger)
        self.stopped_next_action = utils.get_config_action(cfg,
                                                          'playermpd',
                                                          'stopped_next_action',
                                                          'next',
                                                          {'rewind': self.rewind,
                                                           'next': self._next_in_stopped_state,
                                                           'none': lambda: None},
                                                          logger)

        self.mpd_client = mpd.MPDClient()
        self.coverart_cache_manager = CoverartCacheManager()

        # Socket timeout for MPD commands. Without it, an MPD connection that never answers blocks the
        # caller forever while holding the MPD lock, and with it every card, button and Web App action.
        # Ported from upstream PR #2676.
        mpd_timeout = cfg.setndefault('playermpd', 'mpd_timeout', value=10)
        self.mpd_client.timeout = mpd_timeout
        self.mpd_client.idletimeout = mpd_timeout
        self.connect()
        logger.info(f"Connected to MPD Version: {self.mpd_client.mpd_version}")

        #: Called with a folder before MPD plays it. Returns True or False if another player plays the folder,
        #: None if MPD shall play it. Set by the player coordinator.
        self.external_folder_player = None

        self.current_folder_status = {}
        if not self.music_player_status:
            self.music_player_status['player_status'] = {}
            self.music_player_status['audio_folder_status'] = {}
            self.music_player_status.save_to_json()
            self.current_folder_status = {}
            self.music_player_status['player_status']['last_played_folder'] = ''
        else:
            last_played_folder = self.music_player_status['player_status'].get('last_played_folder')
            if last_played_folder:
                # current_folder_status is a dict, but last_played_folder a str
                self.current_folder_status = self.music_player_status['audio_folder_status'].get(last_played_folder, {})
                # Restore the playlist status in mpd
                # But what about playback position?
                self.mpd_client.clear()
                #  This could fail and cause load fail of entire package:
                # self.mpd_client.add(last_played_folder)
                logger.info(f"Last Played Folder: {last_played_folder}")

        # Clear last folder played, as we actually did not play any folder yet
        # Needed for second swipe detection
        # TODO: This will loose the last_played_folder information is the box is started and closed with playing anything...
        # Change this to last_played_folder and shutdown_state (for restoring)
        self.music_player_status['player_status']['last_played_folder'] = ''

        self.old_song = None
        # Snapshot of the last polled MPD status. The poll thread replaces it with a new dict on every change and
        # never mutates a published snapshot, so readers in other threads always get a consistent dict.
        self.mpd_status = {}
        self._published_status = None
        self._mpd_poll_ok = True
        self._saved_state = None
        self._status_saved_at = 0.0
        self.mpd_status_poll_interval = 0.25
        self.mpd_lock = MpdLock(self.mpd_client, self.mpd_host, 6600)
        self.status_is_closing = False
        self._active = False
        # self.status_thread = threading.Timer(self.mpd_status_poll_interval, self._mpd_status_poll).start()

        self.status_thread = multitimer.GenericEndlessTimerClass('mpd.timer_status',
                                                                 self.mpd_status_poll_interval, self._mpd_status_poll)
        self.status_thread.start()

    def exit(self):
        logger.debug("Exit routine of playermpd started")
        self.status_is_closing = True
        self.status_thread.close()
        self.mpd_client.disconnect()
        self.nvm.save_all()
        return self.status_thread.timer_thread

    def connect(self):
        self.mpd_client.connect(self.mpd_host, 6600)

    def set_active(self, active):
        self._active = active
        if active:
            self.mpd_status = {**self.mpd_status, 'provider': 'mpd'}
            self._publish_status(self.mpd_status)
        else:
            self._published_status = None

    def _publish_status(self, status):
        publishing.get_publisher().send('playerstatus', status)
        self._published_status = status

    def decode_2nd_swipe_option(self):
        cfg_2nd_swipe_action = str(cfg.setndefault('playermpd', 'second_swipe_action', 'alias', value='none')).lower()
        self.second_swipe_action = None
        if cfg_2nd_swipe_action not in [*self.second_swipe_action_dict.keys(), 'none', 'custom']:
            logger.error(f"Config mpd.second_swipe_action must be one of "
                         f"{[*self.second_swipe_action_dict.keys(), 'none', 'custom']}. Ignore setting.")
        if cfg_2nd_swipe_action in self.second_swipe_action_dict.keys():
            self.second_swipe_action = self.second_swipe_action_dict[cfg_2nd_swipe_action]
        if cfg_2nd_swipe_action == 'custom':
            custom_action = utils.decode_rpc_call(cfg.getn('playermpd', 'second_swipe_action', default=None))
            self.second_swipe_action = functools.partial(plugs.call_ignore_errors,
                                                         custom_action['package'],
                                                         custom_action['plugin'],
                                                         custom_action['method'],
                                                         custom_action['args'],
                                                         custom_action['kwargs'])

    def mpd_retry_with_mutex(self, mpd_cmd, *args):
        """
        This method adds thread saftey for acceses to mpd via a mutex lock,
        it shall be used for each access to mpd to ensure thread safety
        In case of a communication error the connection will be reestablished and the pending command will be repeated 2 times

        I think this should be refactored to a decorator
        """
        try:
            with self.mpd_lock:
                value = mpd_cmd(*args)
        except Exception as e:
            # Leaving the lock with the exception lets MpdLock reconnect after connection errors
            logger.error(f"{e.__class__.__qualname__}: {e}")
            value = None
        return value

    def _mpd_status_poll(self):
        """
        Poll the status from MPD, store the relevant information in music_player_status
        and publish the player status if it has changed.

        Called every self.mpd_status_poll_interval seconds by an endless timer. It must never raise:
        an exception would end the timer thread and the player status would freeze until the next restart.
        """
        try:
            self._update_status()
        except Exception as e:
            logger.exception(f"MPD status poll failed: {e.__class__.__qualname__}: {e}")

    #: While playing, save the playback position at least this often (seconds)
    STATUS_SAVE_INTERVAL = 30

    def _save_status_if_due(self, state):
        """Save the player status file on every play/pause/stop change and periodically while playing

        Otherwise the position is only stored on a clean shutdown and lost on a power cut.
        The file is only written if its content has changed."""
        now = time.monotonic()
        if state != self._saved_state or (state == 'play' and now - self._status_saved_at >= self.STATUS_SAVE_INTERVAL):
            self.music_player_status.save_to_json()
            self._saved_state = state
            self._status_saved_at = now

    def _read_mpd_status(self):
        """Read status and current song from MPD in one locked step. Returns None if MPD is not reachable."""
        try:
            with self.mpd_lock:
                status = self.mpd_client.status()
                current_song = self.mpd_client.currentsong()
        except Exception as e:
            # Log only the transition to avoid flooding the log (and the SD card) every poll interval
            if self._mpd_poll_ok:
                logger.error(f"Cannot read status from MPD, retrying: {e.__class__.__qualname__}: {e}")
            self._mpd_poll_ok = False
            return None
        if not self._mpd_poll_ok:
            logger.info("Reading status from MPD works again")
            self._mpd_poll_ok = True
        return status, current_song

    def _update_status(self):
        result = self._read_mpd_status()
        if result is None:
            # Keep the last known status. MpdLock reconnects on the next access.
            return
        status, current_song = result

        # Merge into a copy of the previous status. Keys missing from the new MPD answer (e.g. 'pos' once the
        # playlist has ended) keep their last value, which the stopped_*_action handling relies on.
        new_status = dict(self.mpd_status)
        new_status.update(status)
        new_status.update(current_song)
        # Volume is published via the 'volume' component!
        new_status.pop('volume', None)
        if self._active:
            new_status['provider'] = 'mpd'

        # The folder status is shared with RPC calls (play_folder, set_folder_settings) and saved from here
        with self.mpd_lock:
            if current_song.get('file'):
                self._remember_position(status, current_song)
            elif status.get('state') == 'stop' and self.mpd_status.get('state') in ('play', 'pause'):
                # MPD has no current song once the end of the queue is reached
                self._forget_position()

            self.mpd_status = new_status
            self._save_status_if_due(new_status.get('state'))
        # Publish only changes. Subscribers that connect later get the last value from the publisher's cache.
        if self._active and new_status != self._published_status:
            self._publish_status(new_status)

    def _remember_position(self, status, current_song):
        """Store the current song and position in the status of the playing folder (for resume)"""
        folder_status = self.current_folder_status
        state = status.get('state', 'stop')
        if state == 'stop' and folder_status.get('CURRENTFILENAME') == current_song['file']:
            # MPD reports no elapsed time when stopped. Keep the last position of the song, so a stop card
            # (or switching to another player) does not lose the resume position, as in Version 2.
            elapsed = folder_status.get('ELAPSED', '0.0')
        else:
            elapsed = status.get('elapsed', '0.0')
        folder_status['CURRENTFILENAME'] = current_song['file']
        folder_status['CURRENTSONGPOS'] = current_song.get('pos', status.get('song', '0'))
        folder_status['ELAPSED'] = elapsed
        folder_status['PLAYSTATUS'] = status.get('state', 'stop')
        player_status = self.music_player_status['player_status']
        player_status['CURRENTSONGPOS'] = folder_status['CURRENTSONGPOS']
        player_status['CURRENTFILENAME'] = folder_status['CURRENTFILENAME']

    def _forget_position(self):
        """The folder has played to the end: resume starts at the beginning again, as in Version 2"""
        folder_status = self.current_folder_status
        if folder_status.get('CURRENTFILENAME'):
            logger.debug('Playlist finished, resetting the resume position')
        folder_status['CURRENTFILENAME'] = ''
        folder_status['CURRENTSONGPOS'] = '0'
        folder_status['ELAPSED'] = '0.0'
        folder_status['PLAYSTATUS'] = 'stop'

    def _detach_folder(self):
        """Something other than a folder is queued: stop tracking the last folder (status and second swipe)"""
        self.music_player_status['player_status']['last_played_folder'] = ''
        self.current_folder_status = {}

    # Folder status of folders that another player plays (folders with spotify.txt). The status of all
    # folders is kept in one file, so the folder settings in the Web App apply to them as well.

    def attach_external_folder(self, folder: str):
        """Another player plays ``folder`` now

        It becomes the last played folder for next, previous and random folder. Second swipe and resume
        of the folder are handled by the other player, see :func:`store_folder_position`."""
        with self.mpd_lock:
            player_status = self.music_player_status['player_status']
            player_status['last_played_folder'] = folder
            player_status['last_played_recursive'] = False
            # Not linked to the stored status: the MPD queue no longer belongs to a folder
            self.current_folder_status = {}

    def get_folder_status(self, folder: str) -> dict:
        """Return a copy of the stored status of a folder (options and resume position)"""
        with self.mpd_lock:
            return dict(self.music_player_status['audio_folder_status'].get(folder, {}))

    def store_folder_position(self, folder: str, position: dict, save: bool = True):
        """Store the resume position of a folder that another player plays

        :param position: {'file': ..., 'elapsed': seconds, 'state': 'play' | 'pause' | 'stop'}
        :param save: Also write the status file
        """
        with self.mpd_lock:
            folder_status = self.music_player_status['audio_folder_status'].setdefault(folder, {})
            folder_status['CURRENTFILENAME'] = str(position.get('file') or '')
            folder_status['ELAPSED'] = str(position.get('elapsed', '0.0'))
            folder_status['PLAYSTATUS'] = str(position.get('state', 'stop'))
            folder_status.setdefault('CURRENTSONGPOS', '0')
            if save:
                self.music_player_status.save_to_json()

    # MPD can play absolute paths but can find songs in its database only by relative path
    # This function aims to prepare the song_url accordingly
    def harmonize_mpd_url(self, song_url):
        _music_library_path_absolute = os.path.expanduser(components.player.get_music_library_path())
        song_url = song_url.replace(f'{_music_library_path_absolute}/', '')

        return song_url

    @plugs.tag
    def get_player_type_and_version(self):
        with self.mpd_lock:
            value = self.mpd_client.mpd_version()
        return value

    @plugs.tag
    def update(self):
        with self.mpd_lock:
            state = self.mpd_client.update()
        return state

    @plugs.tag
    def update_wait(self):
        state = self.update()
        self._db_wait_for_update(state)
        return state

    @plugs.tag
    def play(self, pos=None):
        """
        Start playback

        Without *pos* playback starts at the current playlist position, which is the behaviour
        of the argument-less call. With *pos* playback starts at that position of the current
        playlist, leaving the playlist itself untouched.

        :param pos: Optional position in the current playlist, counting from 0.
                    A position outside the playlist raises :class:`mpd.base.CommandError`
        """
        with self.mpd_lock:
            if pos is None:
                self.mpd_client.play()
            else:
                self.mpd_client.play(int(pos))

    @plugs.tag
    def stop(self):
        with self.mpd_lock:
            self.mpd_client.stop()

    @plugs.tag
    def pause(self, state: int = 1):
        """Enforce pause to state (1: pause, 0: resume)

        This is what you want as card removal action: pause the playback, so it can be resumed when card is placed
        on the reader again. What happens on re-placement depends on configured second swipe option
        """
        with self.mpd_lock:
            self.mpd_client.pause(state)

    @plugs.tag
    def prev(self):
        logger.debug("Prev")
        if self.mpd_status['state'] == 'stop':
            logger.debug('Player is stopped, calling stopped_prev_action')
            return self.stopped_prev_action()
        try:
            with self.mpd_lock:
                self.mpd_client.previous()
        except mpd.base.CommandError:
            # This shouldn't happen in reality, but we still catch
            # this error to avoid crashing the player thread:
            logger.warning('Failed to go to previous song, ignoring')

    def _prev_in_stopped_state(self):
        with self.mpd_lock:
            self.mpd_client.play(max(0, int(self.mpd_status['pos']) - 1))

    @plugs.tag
    def next(self):
        """Play next track in current playlist"""
        logger.debug("Next")
        if self.mpd_status['state'] == 'stop':
            logger.debug('Player is stopped, calling stopped_next_action')
            return self.stopped_next_action()
        playlist_len = int(self.mpd_status.get('playlistlength', -1))
        current_pos = int(self.mpd_status.get('pos', 0))
        if current_pos == playlist_len - 1:
            logger.debug(f'next() called during last song ({current_pos}) of '
                         f'playlist (len={playlist_len}), running end_of_playlist_next_action.')
            return self.end_of_playlist_next_action()
        try:
            with self.mpd_lock:
                self.mpd_client.next()
        except mpd.base.CommandError:
            # This shouldn't happen in reality, but we still catch
            # this error to avoid crashing the player thread:
            logger.warning('Failed to go to next song, ignoring')

    def _next_in_stopped_state(self):
        pos = int(self.mpd_status['pos']) + 1
        if pos > int(self.mpd_status['playlistlength']) - 1:
            return self.end_of_playlist_next_action()
        with self.mpd_lock:
            self.mpd_client.play(pos)

    @plugs.tag
    def seek(self, new_time):
        """Seek in the current track

        :param new_time: Seconds from the start of the track, or relative as a string with sign ('+15', '-15')
        """
        with self.mpd_lock:
            self.mpd_client.seekcur(new_time)

    @plugs.tag
    def rewind(self):
        """
        Re-start current playlist from first track

        Note: Will not re-read folder config, but leave settings untouched"""
        logger.debug("Rewind")
        with self.mpd_lock:
            self.mpd_client.play(0)

    @plugs.tag
    def replay(self):
        """
        Re-start playing the last-played folder

        Will reset settings to folder config"""
        logger.debug("Replay")
        with self.mpd_lock:
            self.play_folder(self.music_player_status['player_status']['last_played_folder'])

    @plugs.tag
    def toggle(self):
        """Toggle pause state, i.e. do a pause / resume depending on current state. Starts playback when stopped."""
        with self.mpd_lock:
            if self.mpd_status.get('state') == 'stop':
                # MPD ignores pause while stopped
                self.mpd_client.play()
            else:
                self.mpd_client.pause()

    @plugs.tag
    def replay_if_stopped(self):
        """
        Re-start playing the last-played folder unless playlist is still playing

        > [!NOTE]
        > To me this seems much like the behaviour of play,
        > but we keep it as it is specifically implemented in box 2.X"""
        with self.mpd_lock:
            if self.mpd_status['state'] == 'stop':
                self.play_folder(self.music_player_status['player_status']['last_played_folder'])

    # Shuffle
    def _shuffle(self, random):
        # As long as we don't work with waiting lists (aka playlist), this implementation is ok!
        self.mpd_retry_with_mutex(self.mpd_client.random, 1 if random else 0)

    @plugs.tag
    def shuffle(self, option='toggle'):
        if option == 'toggle':
            if self.mpd_status['random'] == '0':
                self._shuffle(1)
            else:
                self._shuffle(0)
        elif option == 'enable':
            self._shuffle(1)
        elif option == 'disable':
            self._shuffle(0)
        else:
            logger.error(f"'{option}' does not exist for 'shuffle'")

    # Repeat
    def _repeatmode(self, mode):
        if mode == 'repeat':
            repeat = 1
            single = 0
        elif mode == 'single':
            repeat = 1
            single = 1
        else:
            repeat = 0
            single = 0

        with self.mpd_lock:
            self.mpd_client.repeat(repeat)
            self.mpd_client.single(single)

    @plugs.tag
    def repeat(self, option='toggle'):
        if option == 'toggle':
            if self.mpd_status['repeat'] == '0':
                self._repeatmode('repeat')
            elif self.mpd_status['repeat'] == '1' and self.mpd_status['single'] == '0':
                self._repeatmode('single')
            else:
                self._repeatmode(None)
        elif option == 'toggle_repeat':
            if self.mpd_status['repeat'] == '0':
                self._repeatmode('repeat')
            else:
                self._repeatmode(None)
        elif option == 'toggle_repeat_single':
            if self.mpd_status['single'] == '0':
                self._repeatmode('single')
            else:
                self._repeatmode(None)
        elif option == 'enable_repeat':
            self._repeatmode('repeat')
        elif option == 'enable_repeat_single':
            self._repeatmode('single')
        elif option == 'disable':
            self._repeatmode(None)
        else:
            logger.error(f"'{option}' does not exist for 'repeat'")

    @plugs.tag
    def get_current_song(self, param):
        return self.mpd_status

    @plugs.tag
    def map_filename_to_playlist_pos(self, filename):
        # self.mpd_client.playlistfind()
        raise NotImplementedError

    @plugs.tag
    def remove(self):
        raise NotImplementedError

    @plugs.tag
    def move(self):
        # song_id = param.get("song_id")
        # step = param.get("step")
        # MPDClient.playlistmove(name, from, to)
        # MPDClient.swapid(song1, song2)
        raise NotImplementedError

    @plugs.tag
    def play_single(self, song_url):
        with self.mpd_lock:
            self._detach_folder()
            self.mpd_client.clear()
            self.mpd_client.addid(song_url)
            self.mpd_client.play()

    @plugs.tag
    def resume(self):
        with self.mpd_lock:
            songpos = self.current_folder_status["CURRENTSONGPOS"]
            elapsed = self.current_folder_status["ELAPSED"]
            self.mpd_client.seek(songpos, elapsed)
            self.mpd_client.play()

    def is_second_swipe(self, folder: str) -> bool:
        """Return whether a card request should run the configured second-swipe action.

        It is a second swipe if the folder is still loaded: not replaced by another folder, an album or a single
        song, and not played to the end. A folder that has finished is started again like on a first swipe."""
        logger.debug(f"last_played_folder = {self.music_player_status['player_status']['last_played_folder']}")
        with self.mpd_lock:
            if self.second_swipe_action is None:
                return False
            if self.music_player_status['player_status']['last_played_folder'] != folder:
                return False
            finished = (self.mpd_status.get('state') == 'stop'
                        and not self.current_folder_status.get('CURRENTFILENAME'))
            return not finished

    @plugs.tag
    def get_second_swipe_action(self) -> str:
        """Return the action for a card of the folder that is playing ('none' if the folder restarts)"""
        return str(cfg.getn('playermpd', 'second_swipe_action', 'alias', default='none')).lower()

    @plugs.tag
    def set_second_swipe_action(self, action: str) -> str:
        """Set and save the second swipe action

        :param action: One of 'toggle', 'play', 'skip', 'rewind', 'replay', 'replay_if_stopped', 'nothing' or
            'none' (the folder restarts). A 'custom' action can only be set in the configuration file.
        """
        action = str(action).strip().lower()
        allowed = [*self.second_swipe_action_dict.keys(), 'none']
        if action not in allowed:
            raise ValueError(f"Second swipe action must be one of {allowed}, not '{action}'")
        cfg.setn('playermpd', 'second_swipe_action', 'alias', value=action)
        self.decode_2nd_swipe_option()
        cfg.save(only_if_changed=True)
        return action

    def play_second_swipe(self):
        """Run the configured second-swipe action."""
        logger.debug('Calling second swipe action')
        self.second_swipe_action()

    @plugs.tag
    def get_single_coverart(self, song_url):
        mp3_file_path = Path(components.player.get_music_library_path(), song_url).expanduser()
        # song_url is relative to the music library root and therefore identifies the
        # audio file uniquely, which the bare filename does not
        cache_filename = self.coverart_cache_manager.get_cache_filename(mp3_file_path, song_url)

        return cache_filename

    @plugs.tag
    def get_album_coverart(self, albumartist: str, album: str):
        song_list = self.list_songs_by_artist_and_album(albumartist, album)

        return self.get_single_coverart(song_list[0]['file'])

    @plugs.tag
    def flush_coverart_cache(self):
        """
        Deletes the Cover Art Cache
        """

        return self.coverart_cache_manager.flush_cache()

    @plugs.tag
    def get_folder_content(self, folder: str):
        """
        Get the folder content as content list with meta-information. Depth is always 1.

        Call repeatedly to descend in hierarchy

        :param folder: Folder path relative to music library path
        """
        plc = playlistgenerator.PlaylistCollector(components.player.get_music_library_path())
        plc.get_directory_content(folder)
        return plc.playlist

    @plugs.tag
    def play_folder(self, folder: str, recursive: bool = False) -> bool:
        """
        Playback a music folder.

        Folder content is added to the playlist as described by :mod:`jukebox.playlistgenerator`.
        The playlist is cleared first.

        :param folder: Folder path relative to music library path
        :param recursive: Add folder recursively
        :return: False if the folder has nothing to play (the queue is kept)
        """
        external_folder_player = getattr(self, 'external_folder_player', None)
        if external_folder_player is not None:
            # Folders that another player plays (spotify.txt), also for next, previous and random folder
            handled = external_folder_player(folder)
            if handled is not None:
                return handled
        logger.info(f"Play folder: '{folder}'")
        # Build the playlist before touching the queue and outside the MPD lock: it may fetch podcast feeds
        # over the network, and the status poll needs the lock meanwhile.
        plc = playlistgenerator.PlaylistCollector(components.player.get_music_library_path())
        plc.parse(folder, recursive)
        if not plc.playlist:
            logger.error(f"Nothing to play in folder '{folder}'. Keeping the current queue.")
            return False

        with self.mpd_lock:
            self.mpd_client.clear()
            queued = []
            uri = '--unset--'
            try:
                for uri in plc:
                    self.mpd_client.addid(uri)
                    queued.append(uri)
            except mpd.base.CommandError as e:
                logger.error(f"{e.__class__.__qualname__}: {e} at uri {uri}")
            except Exception as e:
                logger.error(f"{e.__class__.__qualname__}: {e} at uri {uri}")

            self.music_player_status['player_status']['last_played_folder'] = folder
            self.music_player_status['player_status']['last_played_recursive'] = bool(recursive)
            self.current_folder_status = self.music_player_status['audio_folder_status'].setdefault(folder, {})

            options = self._folder_options(self.current_folder_status)
            self._apply_playback_modes(options)
            start = self._resume_position(self.current_folder_status, queued) if options['resume'] else None
            if start is None:
                self.mpd_client.play()
            else:
                pos, elapsed = start
                logger.info(f"Resume '{folder}' at song {pos}, {elapsed:.1f} s")
                try:
                    self.mpd_client.seek(pos, elapsed)
                except mpd.base.CommandError as e:
                    # e.g. streams cannot seek
                    logger.warning(f"Cannot seek to {elapsed:.1f} s ({e}), playing from the beginning of the song")
                    self.mpd_client.play(pos)
        return True

    def _sibling_folders(self, folder: str):
        """Folders next to ``folder`` (same parent), sorted like the folder view; hidden folders are skipped"""
        parent = os.path.dirname(folder.rstrip('/'))
        root = os.path.expanduser(components.player.get_music_library_path())
        try:
            with os.scandir(os.path.join(root, parent)) as entries:
                names = [entry.name for entry in entries
                         if entry.is_dir(follow_symlinks=True) and not entry.name.startswith('.')]
        except OSError as e:
            logger.error(f"Cannot list folders in '{parent or '.'}': {e}")
            return []
        return [os.path.join(parent, name) for name in sorted(names, key=str.casefold)]

    def _play_neighbour_folder(self, step: int):
        player_status = self.music_player_status['player_status']
        current = player_status.get('last_played_folder') or ''
        recursive = player_status.get('last_played_recursive', True) if current else True
        folders = self._sibling_folders(current)
        if current:
            try:
                index = folders.index(current.rstrip('/'))
            except ValueError:
                logger.warning(f"Folder '{current}' not found among its neighbours, cannot navigate")
                return None
        else:
            if step < 0:
                logger.info('No folder playing, nothing before it')
                return None
            # Nothing playing (e.g. after start): begin with the first folder of the library
            index = -1
        # Skip folders without anything to play. Stop at the first or last folder, no wrap around.
        candidates = folders[index + 1:] if step > 0 else list(reversed(folders[:index]))
        for candidate in candidates:
            if self.play_folder(candidate, recursive):
                return candidate
        logger.info(f"No {'next' if step > 0 else 'previous'} folder to play after '{current}'")
        return None

    #: File endings that make a folder playable
    _PLAYABLE_ENDINGS = tuple(sorted(library.AUDIO_EXTENSIONS)) + library.TEXT_FILE_ENDINGS + ('.m3u',)

    def _playable_folders(self):
        """All library folders that contain music, a stream, a podcast or a playlist directly"""
        root = os.path.expanduser(components.player.get_music_library_path())
        folders = []
        for directory, subdirs, files in os.walk(root, followlinks=True):
            subdirs[:] = [d for d in subdirs if not d.startswith('.')]
            if any(name.casefold().endswith(self._PLAYABLE_ENDINGS) for name in files if not name.startswith('.')):
                relative = os.path.relpath(directory, root)
                if relative != '.':
                    folders.append(relative)
        return sorted(folders, key=str.casefold)

    @plugs.tag
    def play_random_folder(self):
        """Play a random folder of the library (other than the current one), like CMDRANDFOLD in Version 2"""
        current = self.music_player_status['player_status'].get('last_played_folder')
        folders = [folder for folder in self._playable_folders() if folder != current]
        random.shuffle(folders)
        for folder in folders:
            if self.play_folder(folder, recursive=False):
                return folder
        logger.info('No folder to play at random')
        return None

    @plugs.tag
    def play_random_track(self):
        """Jump to a random track of the current playlist, like CMDRANDTRACK in Version 2"""
        with self.mpd_lock:
            length = int(self.mpd_client.status().get('playlistlength', 0))
            if length == 0:
                logger.info('Playlist is empty, no random track to play')
                return None
            current = self.mpd_status.get('song')
            choices = [pos for pos in range(length) if str(pos) != current] or [0]
            pos = random.choice(choices)
            self.mpd_client.play(pos)
        return pos

    @plugs.tag
    def play_next_folder(self):
        """Play the next folder next to the current one (alphabetical order). Stops at the last folder.

        If nothing has been played yet, the first folder of the library starts."""
        return self._play_neighbour_folder(1)

    @plugs.tag
    def play_prev_folder(self):
        """Play the previous folder next to the current one (alphabetical order). Stops at the first folder."""
        return self._play_neighbour_folder(-1)

    @staticmethod
    def _folder_options(folder_status) -> dict:
        return {name: folder_status.get(key, 'OFF') == 'ON' for name, key in FOLDER_OPTIONS.items()}

    def _apply_playback_modes(self, options):
        self.mpd_client.random(1 if options['shuffle'] else 0)
        self.mpd_client.repeat(1 if options['loop'] else 0)
        self.mpd_client.single(1 if options['single'] else 0)

    def _resume_position(self, folder_status, queued):
        """Return (queue position, elapsed seconds) of the stored song, or None to start at the beginning"""
        filename = folder_status.get('CURRENTFILENAME')
        if not filename:
            return None
        target = self.harmonize_mpd_url(filename)
        for pos, uri in enumerate(queued):
            if self.harmonize_mpd_url(uri) == target:
                try:
                    elapsed = max(0.0, float(folder_status.get('ELAPSED') or 0))
                except ValueError:
                    elapsed = 0.0
                return pos, elapsed
        logger.info(f"'{filename}' is no longer in the folder, playing from the beginning")
        return None

    @plugs.tag
    def get_folder_settings(self, folder: str) -> dict:
        """Return the playback options of a folder: resume, shuffle, loop and single (all bool)

        :param folder: Folder path relative to music library path
        """
        with self.mpd_lock:
            return self._folder_options(self.music_player_status['audio_folder_status'].get(folder, {}))

    @plugs.tag
    def set_folder_settings(self, folder: str, resume=None, shuffle=None, loop=None, single=None) -> dict:
        """Set the playback options of a folder. Options that are not given stay as they are.

        The options are used whenever the folder starts playing. If the folder is playing, shuffle, loop and
        single take effect immediately. ``loop`` repeats the folder, ``single`` stops after the current song
        (with ``loop``: repeats the current song), ``resume`` continues where the folder was left.

        :param folder: Folder path relative to music library path
        """
        values = {'RESUME': resume, 'SHUFFLE': shuffle, 'LOOP': loop, 'SINGLE': single}
        converted = {key: _as_on_off(value) for key, value in values.items() if value is not None}
        with self.mpd_lock:
            folder_status = self.music_player_status['audio_folder_status'].setdefault(folder, {})
            folder_status.update(converted)
            options = self._folder_options(folder_status)
            if folder == self.music_player_status['player_status'].get('last_played_folder'):
                self._apply_playback_modes(options)
            self.music_player_status.save_to_json()
        logger.info(f"Folder settings for '{folder}': {options}")
        return options

    @plugs.tag
    def play_album(self, albumartist: str, album: str):
        """
        Playback a album found in MPD database.

        All album songs are added to the playlist
        The playlist is cleared first.

        :param albumartist: Artist of the Album provided by MPD database
        :param album: Album name provided by MPD database
        """
        with self.mpd_lock:
            logger.info(f"Play album: '{album}' by '{albumartist}")
            self._detach_folder()
            self.mpd_client.clear()
            self.mpd_retry_with_mutex(self.mpd_client.findadd, 'albumartist', albumartist, 'album', album)
            self.mpd_client.play()

    @plugs.tag
    def queue_load(self, folder):
        # There was something playing before -> stop and save state
        # Clear the queue
        # Check / Create the playlist
        #  - not needed if same folder is played again? Buf what if files have been added a mpc update has been run?
        #  - and this a re-trigger to start the new playlist
        # If we must update the playlists everytime anyway why write them to file and not just keep them in the queue?
        # Load the playlist
        # Get folder config and apply settings
        pass

    @plugs.tag
    def playerstatus(self):
        return self.mpd_status

    @plugs.tag
    def playlistinfo(self):
        with self.mpd_lock:
            value = self.mpd_client.playlistinfo()
        return value

    # Attention: MPD.listal will consume a lot of memory with large libs.. should be refactored at some point
    @plugs.tag
    def list_all_dirs(self):
        with self.mpd_lock:
            result = self.mpd_client.listall()
            # list = [entry for entry in list if 'directory' in entry]
        return result

    @plugs.tag
    def list_albums(self):
        with self.mpd_lock:
            album_list = self.mpd_retry_with_mutex(self.mpd_client.list, 'album', 'group', 'albumartist')

        return [
            {
                **entry,
                'provider': 'mpd',
                'content_uri': None,
                'cover_url': None,
                'content_type': 'album',
            }
            for entry in (album_list or [])
        ]

    def library_source(self):
        return {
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

    def list_library_items(self, content_types=None):
        if content_types is not None and 'album' not in content_types:
            return []
        return self.list_albums()

    @plugs.tag
    def list_songs_by_artist_and_album(self, albumartist, album):
        with self.mpd_lock:
            song_list = self.mpd_retry_with_mutex(self.mpd_client.find, 'albumartist', albumartist, 'album', album)

        return [
            {**song, 'provider': 'mpd', 'cover_url': None}
            for song in (song_list or [])
        ]

    @plugs.tag
    def get_song_by_url(self, song_url):
        song_url = self.harmonize_mpd_url(song_url)

        with self.mpd_lock:
            song = self.mpd_retry_with_mutex(self.mpd_client.find, 'file', song_url)

        return [
            {**entry, 'provider': 'mpd', 'cover_url': None}
            for entry in (song or [])
        ]

    def get_volume(self):
        """
        Get the current volume

        For volume control do not use directly, but use through the plugin 'volume',
        as the user may have configured a volume control manager other than MPD"""
        with self.mpd_lock:
            volume = self.mpd_client.status().get('volume')
        return int(volume)

    def set_volume(self, volume):
        """
        Set the volume

        For volume control do not use directly, but use through the plugin 'volume',
        as the user may have configured a volume control manager other than MPD"""
        with self.mpd_lock:
            self.mpd_client.setvol(volume)
        return self.get_volume()

    def _db_wait_for_update(self, update_id: int):
        logger.debug("Waiting for update to finish")
        while self._db_is_updating(update_id):
            # a little throttling
            time.sleep(0.1)

    def _db_is_updating(self, update_id: int):
        with self.mpd_lock:
            _status = self.mpd_client.status()
            _cur_update_id = _status.get('updating_db')
            if _cur_update_id is not None and int(_cur_update_id) <= int(update_id):
                return True
            else:
                return False
