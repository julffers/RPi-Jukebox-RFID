import logging
import os
import threading
from typing import Any, Dict, Optional

import jukebox.plugs as plugs

from .playcontentcallback import PlayCardState, PlayContentCallbacks


logger = logging.getLogger('jb.player')

#: Name of the backend that plays library folders with a spotify.txt
SPOTIFY_BACKEND = 'spotify'


class PlayerCoordinator:
    """Provider-neutral facade for playback and content backends."""

    def __init__(self, play_card_callbacks: Optional[PlayContentCallbacks] = None):
        self._backends: Dict[str, Any] = {}
        self._default_backend_name: Optional[str] = None
        self._active_backend_name: Optional[str] = None
        self._lock = threading.RLock()
        self._play_card_callbacks = play_card_callbacks

    def register_backend(self, name: str, backend: Any, make_active: bool = False) -> None:
        """Register a backend, selecting the first registered backend by default."""
        if not name:
            raise ValueError("Player backend name must not be empty")
        with self._lock:
            if name in self._backends:
                raise ValueError(f"Player backend '{name}' is already registered")
            self._backends[name] = backend
            if self._default_backend_name is None:
                self._default_backend_name = name
                if hasattr(backend, 'external_folder_player'):
                    # Lets the folder backend hand Spotify folders over, e.g. for next and random folder
                    backend.external_folder_player = self._play_external_folder
            if self._active_backend_name is None or make_active:
                self._select_backend(name)

    @staticmethod
    def _set_backend_active(backend: Any, active: bool) -> None:
        set_active = getattr(backend, 'set_active', None)
        if callable(set_active):
            set_active(active)

    def _get_backend(self, name: str) -> Any:
        try:
            return self._backends[name]
        except KeyError:
            available = ', '.join(self._backends) or 'none'
            raise KeyError(
                f"Unknown player backend '{name}'. Available backends: {available}"
            ) from None

    def _get_active_backend(self) -> Any:
        if self._active_backend_name is None:
            raise RuntimeError("No player backend is registered")
        return self._get_backend(self._active_backend_name)

    def _get_default_backend_name(self) -> str:
        if self._default_backend_name is None:
            raise RuntimeError("No player backend is registered")
        return self._default_backend_name

    def _select_backend(self, name: str) -> Any:
        backend = self._get_backend(name)
        if self._active_backend_name == name:
            return backend
        if self._active_backend_name is not None:
            active_backend = self._get_active_backend()
            try:
                self._call_backend(active_backend, 'stop')
            except Exception as error:
                # E.g. Spotify without internet or during a rate limit: other content must still play
                logger.warning("Could not stop player backend '%s': %s", self._active_backend_name, error)
            self._set_backend_active(active_backend, False)
        self._active_backend_name = name
        self._set_backend_active(backend, True)
        logger.info(f"Selected player backend '{name}'")
        return backend

    def _content_backend_name(self, provider=None, content_uri=None) -> str:
        if isinstance(content_uri, str) and content_uri.startswith('spotify:'):
            return provider or 'spotify'
        return provider or self._get_default_backend_name()

    def _content_backend(self, provider=None, content_uri=None) -> Any:
        return self._select_backend(
            self._content_backend_name(provider, content_uri)
        )

    def _call_backend(self, backend: Any, method: str, *args, **kwargs):
        func = getattr(backend, method, None)
        if not callable(func):
            backend_name = backend.__class__.__name__
            raise NotImplementedError(
                f"Player backend '{backend_name}' does not support '{method}'"
            )
        return func(*args, **kwargs)

    def _call_named(self, backend_name: str, method: str, *args, **kwargs):
        with self._lock:
            return self._call_backend(
                self._get_backend(backend_name),
                method,
                *args,
                **kwargs,
            )

    def _call_default(self, method: str, *args, **kwargs):
        return self._call_named(
            self._get_default_backend_name(),
            method,
            *args,
            **kwargs,
        )

    def _call_active(self, method: str, *args, **kwargs):
        with self._lock:
            return self._call_backend(self._get_active_backend(), method, *args, **kwargs)

    @plugs.tag
    def list_backends(self):
        with self._lock:
            return list(self._backends)

    @plugs.tag
    def get_active_backend(self):
        with self._lock:
            return self._active_backend_name

    @plugs.tag
    def get_default_backend(self):
        with self._lock:
            return self._default_backend_name

    @plugs.tag
    def select_backend(self, name: str):
        """Stop the current backend and select another registered backend."""
        with self._lock:
            self._select_backend(name)
            return name

    @plugs.tag
    def get_player_type_and_version(self):
        return self._call_active('get_player_type_and_version')

    @plugs.tag
    def update(self):
        return self._call_default('update')

    @plugs.tag
    def update_wait(self):
        return self._call_default('update_wait')

    @plugs.tag
    def play(self, pos=None):
        """
        Start playback on the active backend

        :param pos: Optional position in the backend's current playlist, counting from 0.
                    Omit to start at the current position
        """
        # Forward only when given, so backends with an argument-less play() keep working
        if pos is None:
            return self._call_active('play')
        return self._call_active('play', pos)

    @plugs.tag
    def stop(self):
        return self._call_active('stop')

    @plugs.tag
    def pause(self, state: int = 1):
        return self._call_active('pause', state)

    @plugs.tag
    def prev(self):
        return self._call_active('prev')

    @plugs.tag
    def next(self):
        return self._call_active('next')

    @plugs.tag
    def seek(self, new_time):
        return self._call_active('seek', new_time)

    @plugs.tag
    def seek_forward(self, seconds: int = 15):
        """Seek forward in the current track (default 15 s, like CMDSEEKFORW in Version 2)"""
        return self._call_active('seek', f'+{abs(int(seconds))}')

    @plugs.tag
    def seek_back(self, seconds: int = 15):
        """Seek back in the current track (default 15 s, like CMDSEEKBACK in Version 2)"""
        return self._call_active('seek', f'-{abs(int(seconds))}')

    @plugs.tag
    def rewind(self):
        return self._call_active('rewind')

    @plugs.tag
    def replay(self):
        return self._call_active('replay')

    @plugs.tag
    def toggle(self):
        return self._call_active('toggle')

    @plugs.tag
    def replay_if_stopped(self):
        return self._call_active('replay_if_stopped')

    @plugs.tag
    def shuffle(self, option='toggle'):
        return self._call_active('shuffle', option)

    @plugs.tag
    def repeat(self, option='toggle'):
        return self._call_active('repeat', option)

    @plugs.tag
    def get_current_song(self, param):
        return self._call_active('get_current_song', param)

    @plugs.tag
    def map_filename_to_playlist_pos(self, filename):
        return self._call_active('map_filename_to_playlist_pos', filename)

    @plugs.tag
    def remove(self):
        return self._call_active('remove')

    @plugs.tag
    def move(self):
        return self._call_active('move')

    @plugs.tag
    def play_single(self, song_url, provider=None):
        with self._lock:
            backend = self._content_backend(provider, song_url)
            return self._call_backend(backend, 'play_single', song_url)

    @plugs.tag
    def resume(self):
        return self._call_active('resume')

    @plugs.tag
    def play_random_folder(self):
        """Play a random folder of the library"""
        with self._lock:
            return self._call_backend(self._content_backend(), 'play_random_folder')

    @plugs.tag
    def play_random_track(self):
        """Jump to a random track of the current playlist"""
        return self._call_active('play_random_track')

    @plugs.tag
    def play_next_folder(self):
        """Play the folder after the current one"""
        with self._lock:
            return self._call_backend(self._content_backend(), 'play_next_folder')

    @plugs.tag
    def play_prev_folder(self):
        """Play the folder before the current one"""
        with self._lock:
            return self._call_backend(self._content_backend(), 'play_prev_folder')

    @plugs.tag
    def get_folder_settings(self, folder: str):
        """Playback options (resume, shuffle, loop, single) of a folder"""
        return self._call_default('get_folder_settings', folder)

    @plugs.tag
    def set_folder_settings(self, folder: str, resume=None, shuffle=None, loop=None, single=None):
        """Set playback options of a folder. Options that are not given stay as they are."""
        return self._call_default('set_folder_settings', folder,
                                  resume=resume, shuffle=shuffle, loop=loop, single=single)

    @plugs.tag
    def get_second_swipe_action(self):
        return self._call_default('get_second_swipe_action')

    @plugs.tag
    def set_second_swipe_action(self, action: str):
        return self._call_default('set_second_swipe_action', action)

    # Library folders with a spotify.txt (Version 2 format) are played by the Spotify backend. Their folder
    # options and resume position are stored by the default backend together with all other folders.

    def _spotify_folder_uri(self, folder):
        """Return (is_spotify_folder, Spotify URI or None) for a library folder"""
        from components.player import get_music_library_path
        from jukebox.library import resolve_library_path
        from .spotify import SPOTIFY_FOLDER_FILE, read_spotify_folder

        root = get_music_library_path()
        if not root or not folder:
            return False, None
        try:
            # Symbolic links inside the library may point anywhere, but the folder must not escape it
            path = str(resolve_library_path(os.path.expanduser(root), str(folder), allow_root=False,
                                            resolve_symlinks=False))
        except Exception:
            return False, None
        try:
            with os.scandir(path) as entries:
                is_spotify = any(entry.name.casefold().endswith(SPOTIFY_FOLDER_FILE) for entry in entries)
        except OSError:
            return False, None
        return (True, read_spotify_folder(path)) if is_spotify else (False, None)

    def _play_external_folder(self, folder, card=False):
        """Play a folder with spotify.txt. Returns None for other folders, else whether playback started."""
        with self._lock:
            is_spotify, uri = self._spotify_folder_uri(folder)
            if not is_spotify:
                return None
            if SPOTIFY_BACKEND not in self._backends:
                logger.warning(f"'{folder}' is a Spotify folder, but Spotify is not enabled")
                return False
            if uri is None:
                logger.error(f"'{folder}' has no valid Spotify link in spotify.txt")
                return False
            spotify = self._get_backend(SPOTIFY_BACKEND)
            if (card and self._active_backend_name == SPOTIFY_BACKEND
                    and getattr(spotify, 'current_folder', None) == folder):
                action = self._call_default('get_second_swipe_action')
                if action in self._SPOTIFY_SECOND_SWIPE:
                    if self._play_card_callbacks is not None:
                        self._play_card_callbacks.run_callbacks(folder, PlayCardState.secondSwipe)
                    logger.debug(f"Second swipe on Spotify folder '{folder}': {action}")
                    method = self._SPOTIFY_SECOND_SWIPE[action]
                    if method is not None:
                        self._call_backend(spotify, method)
                    return True
            if card and self._play_card_callbacks is not None:
                self._play_card_callbacks.run_callbacks(folder, PlayCardState.firstSwipe)

            options = self._call_default('get_folder_settings', folder)
            status = self._call_default('get_folder_status', folder)
            resume = None
            if options.get('resume') and str(status.get('CURRENTFILENAME', '')).startswith('spotify:'):
                try:
                    elapsed = max(0.0, float(status.get('ELAPSED') or 0))
                except ValueError:
                    elapsed = 0.0
                resume = (status['CURRENTFILENAME'], elapsed)
            logger.info(f"Play Spotify folder '{folder}': {uri}")
            self._select_backend(SPOTIFY_BACKEND)
            self._call_default('attach_external_folder', folder)
            spotify.folder_position_listener = self._store_folder_position
            spotify.play_folder_uri(folder, uri, shuffle=options.get('shuffle', False),
                                    loop=options.get('loop', False), single=options.get('single', False),
                                    resume=resume)
            return True

    #: Second swipe actions on a Spotify folder: action -> Spotify backend method.
    #: 'none' (restart, with resume if enabled) and 'custom' start the folder again like a first swipe.
    _SPOTIFY_SECOND_SWIPE = {
        'toggle': 'toggle',
        'play': 'play',
        'skip': 'next',
        'rewind': 'restart_folder',
        'replay': 'replay',
        'replay_if_stopped': 'replay_if_stopped',
        # Ignore the card while its folder is playing
        'nothing': None,
    }

    def _store_folder_position(self, folder, position, save):
        # Called from the Spotify status poll thread. The default backend locks its status itself,
        # the coordinator lock is not needed (and may be held while Spotify answers a request).
        self._call_backend(self._get_backend(self._get_default_backend_name()),
                           'store_folder_position', folder, position, save)

    @plugs.tag
    def play_card(self, folder: str, recursive: bool = False):
        with self._lock:
            handled = self._play_external_folder(folder, card=True)
            if handled is not None:
                return handled
            backend = self._content_backend()
            is_second_swipe = self._call_backend(backend, 'is_second_swipe', folder)
            if is_second_swipe:
                if self._play_card_callbacks is not None:
                    self._play_card_callbacks.run_callbacks(folder, PlayCardState.secondSwipe)
                return self._call_backend(backend, 'play_second_swipe')

            if self._play_card_callbacks is not None:
                self._play_card_callbacks.run_callbacks(folder, PlayCardState.firstSwipe)
            return self._call_backend(backend, 'play_folder', folder, recursive)

    @plugs.tag
    def get_single_coverart(self, song_url, provider=None):
        return self._call_named(
            self._content_backend_name(provider, song_url),
            'get_single_coverart',
            song_url,
        )

    @plugs.tag
    def get_album_coverart(
            self,
            albumartist: str,
            album: str,
            content_uri=None,
            provider=None):
        backend_name = self._content_backend_name(provider, content_uri)
        args = (albumartist, album, content_uri) if content_uri else (albumartist, album)
        return self._call_named(backend_name, 'get_album_coverart', *args)

    @plugs.tag
    def flush_coverart_cache(self):
        return self._call_default('flush_coverart_cache')

    @plugs.tag
    def get_folder_content(self, folder: str):
        return self._call_default('get_folder_content', folder)

    @plugs.tag
    def play_folder(self, folder: str, recursive: bool = False) -> None:
        with self._lock:
            handled = self._play_external_folder(folder)
            if handled is not None:
                return handled
            backend = self._content_backend()
            return self._call_backend(backend, 'play_folder', folder, recursive)

    @plugs.tag
    def play_album(
            self,
            albumartist: str,
            album: str,
            content_uri=None,
            provider=None):
        with self._lock:
            backend = self._content_backend(provider, content_uri)
            args = (albumartist, album, content_uri) if content_uri else (albumartist, album)
            return self._call_backend(backend, 'play_album', *args)

    @plugs.tag
    def queue_load(self, folder):
        return self._call_default('queue_load', folder)

    @plugs.tag
    def playerstatus(self):
        return self._call_active('playerstatus')

    @plugs.tag
    def playlistinfo(self):
        return self._call_active('playlistinfo')

    @plugs.tag
    def list_all_dirs(self):
        return self._call_default('list_all_dirs')

    @plugs.tag
    def list_albums(self, provider=None):
        with self._lock:
            if provider:
                return self._call_backend(
                    self._get_backend(provider),
                    'list_albums',
                )
            if len(self._backends) == 1:
                return self._call_backend(
                    next(iter(self._backends.values())),
                    'list_albums',
                )

            result = []
            for name, backend in self._backends.items():
                try:
                    result.extend(self._call_backend(backend, 'list_albums') or [])
                except Exception as error:
                    logger.warning("Could not read '%s' player catalog: %s", name, error)
            return result

    @plugs.tag
    def list_library_sources(self):
        with self._lock:
            result = []
            for backend in self._backends.values():
                source = getattr(backend, 'library_source', None)
                if callable(source):
                    source_metadata = source()
                    if source_metadata:
                        result.append(source_metadata)
            return result

    @plugs.tag
    def list_library_items(self, provider=None, content_types=None):
        with self._lock:
            backend_names = [provider] if provider else list(self._backends)
            result = []
            for name in backend_names:
                backend = self._get_backend(name)
                try:
                    result.extend(
                        self._call_backend(
                            backend,
                            'list_library_items',
                            content_types,
                        ) or []
                    )
                except Exception as error:
                    if provider:
                        raise
                    logger.warning("Could not read '%s' player catalog: %s", name, error)
            return result

    @plugs.tag
    def list_songs_by_artist_and_album(
            self,
            albumartist,
            album,
            content_uri=None,
            provider=None):
        backend_name = self._content_backend_name(provider, content_uri)
        args = (albumartist, album, content_uri) if content_uri else (albumartist, album)
        return self._call_named(
            backend_name,
            'list_songs_by_artist_and_album',
            *args,
        )

    @plugs.tag
    def get_song_by_url(self, song_url, provider=None):
        return self._call_named(
            self._content_backend_name(provider, song_url),
            'get_song_by_url',
            song_url,
        )

    def get_volume(self):
        return self._call_active('get_volume')

    def set_volume(self, volume):
        return self._call_active('set_volume', volume)

    def exit(self):
        with self._lock:
            return [
                self._call_backend(backend, 'exit')
                for backend in reversed(list(self._backends.values()))
            ]
