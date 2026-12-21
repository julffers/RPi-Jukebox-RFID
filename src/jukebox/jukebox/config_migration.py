"""
Migrate the configuration files in ``shared/settings`` to the current version

An update keeps the user's ``jukebox.yaml`` and ``logger.yaml``. New releases may rename,
move or remove keys. The migration applies these changes step by step and keeps all
other user values, also the ones that differ from the defaults.

``jukebox.yaml`` carries its schema version in the top-level key ``config_version``.
A file without the key is version 1 (Jukebox 3.6 and earlier). New keys are only added
when a migration step introduces them, so values a user removed on purpose (e.g.
``pulse.startup_volume`` to keep the volume) are not added again on every start.

``logger.yaml`` has no version; its steps are idempotent.

The migration runs when the Jukebox starts (see ``run_jukebox.py``) and in the installer
when it keeps an existing configuration. It can be called manually::

    $ ./run_migrate_config.py --dry-run
"""
import copy
import logging
import os
import shutil
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap

import jukebox.cfghandler

logger = logging.getLogger('jb.config_migration')

#: Version of the ``jukebox.yaml`` schema of this release
CURRENT_VERSION = 3

_script_path = os.path.dirname(os.path.realpath(__file__))
DEFAULT_SETTINGS_DIR = os.path.abspath(os.path.join(_script_path, '../../../resources/default-settings'))


class MigrationError(Exception):
    """A configuration file cannot be migrated (e.g. it is no valid YAML)"""


@dataclass
class FileResult:
    """Result of the migration of one file"""
    filename: str
    changes: List[str] = field(default_factory=list)
    from_version: Optional[int] = None
    to_version: Optional[int] = None
    backup: Optional[str] = None

    @property
    def changed(self) -> bool:
        return bool(self.changes)


# ---------------------------------------------------------------------------
# Helpers working on ruamel round-trip data
# ---------------------------------------------------------------------------

_MISSING = object()


def _get(data, path, default=None):
    node = data
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return default
        node = node[key]
    return node


def _has(data, path) -> bool:
    return _get(data, path, default=_MISSING) is not _MISSING


def _parent(data, path, create: bool):
    node = data
    for key in path[:-1]:
        if not isinstance(node, dict):
            return None
        if key not in node or node[key] is None:
            if not create:
                return None
            node[key] = CommentedMap()
        node = node[key]
    return node if isinstance(node, dict) else None


def _set(data, path, value) -> bool:
    parent = _parent(data, path, create=True)
    if parent is None:
        return False
    parent[path[-1]] = value
    return True


def _delete(data, path) -> bool:
    parent = _parent(data, path, create=False)
    if parent is None or path[-1] not in parent:
        return False
    del parent[path[-1]]
    return True


def _dotted(path) -> str:
    return '.'.join(str(key) for key in path)


def _add_default(data, defaults, path, changes: List[str], fallback=None) -> None:
    """Add the default value of ``path`` when the user configuration does not have the key"""
    if _has(data, path):
        return
    value = _get(defaults, path, default=_MISSING)
    if value is _MISSING or value is None:
        if fallback is None:
            return
        value = fallback
    if _set(data, path, copy.deepcopy(value)):
        changes.append(f"Added '{_dotted(path)}'")


def _rename(data, old_path, new_path, changes: List[str]) -> None:
    """Move a value to a new key unless the new key exists already"""
    if not _has(data, old_path):
        return
    value = _get(data, old_path)
    _delete(data, old_path)
    if _has(data, new_path):
        changes.append(f"Removed '{_dotted(old_path)}' (replaced by '{_dotted(new_path)}')")
    else:
        _set(data, new_path, value)
        changes.append(f"Renamed '{_dotted(old_path)}' to '{_dotted(new_path)}'")


def _remove(data, path, changes: List[str], reason: str) -> None:
    if _delete(data, path):
        changes.append(f"Removed '{_dotted(path)}' ({reason})")


# ---------------------------------------------------------------------------
# Migration steps for jukebox.yaml
# Each step migrates from version N to N + 1
# ---------------------------------------------------------------------------

def _jukebox_v1_to_v2(data, defaults, changes: List[str]) -> None:
    """Jukebox 3.6 to 3.7"""
    # Player abstraction for MPD and Spotify ('playermpd' still works as compatibility plugin)
    if _get(data, ('modules', 'named', 'player')) == 'playermpd':
        _set(data, ('modules', 'named', 'player'), 'player.plugin')
        changes.append("Changed 'modules.named.player' from 'playermpd' to 'player.plugin'")

    # The Web App talks to the HTTP API (port of the former RPC websocket) behind nginx
    websocket_port = _get(data, ('rpc', 'websocket_port'))
    if not isinstance(_get(data, ('api',)), dict):
        api = copy.deepcopy(_get(defaults, ('api',)))
        if not isinstance(api, dict):
            api = CommentedMap()
        api.setdefault('bind_address', '127.0.0.1')
        api.setdefault('port', 5556)
        if isinstance(websocket_port, int) and websocket_port > 0:
            api['port'] = websocket_port
        _set(data, ('api',), api)
        changes.append(f"Added 'api' (port {api['port']})")
    _remove(data, ('rpc', 'websocket_port'), changes, 'replaced by api.port')
    _remove(data, ('publishing', 'websocket_port'), changes, 'websocket publishing was removed')

    # Fade-out timer works with a single timeout now
    _remove(data, ('timers', 'volume_fade_out'), changes, 'replaced by timers.volume_fadeout')
    _add_default(data, defaults, ('timers', 'volume_fadeout'), changes)

    # New settings
    _add_default(data, defaults, ('jingle', 'play_startup_sound'), changes, fallback=True)
    _add_default(data, defaults, ('jingle', 'play_shutdown_sound'), changes, fallback=True)
    _add_default(data, defaults, ('playermpd', 'mpd_timeout'), changes)
    _add_default(data, defaults, ('players', 'spotify'), changes)
    _add_default(data, defaults, ('logging', 'debug'), changes, fallback=False)


def _jukebox_v2_to_v3(data, defaults, changes: List[str]) -> None:
    """ZeroMQ was removed: all clients use the HTTP API (``api.port``)"""
    for section in ('rpc', 'publishing'):
        for key in ('tcp_port', 'bind_address'):
            _remove(data, (section, key), changes, 'ZeroMQ was removed, clients use the HTTP API')
        if section in data and not data[section]:
            del data[section]


#: Step from version N to N + 1, indexed by N
JUKEBOX_STEPS: Dict[int, Callable] = {
    1: _jukebox_v1_to_v2,
    2: _jukebox_v2_to_v3,
}


def config_version(data) -> int:
    version = data.get('config_version', 1) if isinstance(data, dict) else 1
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise MigrationError(f"Invalid config_version '{version}'")
    return version


def migrate_jukebox_data(data, defaults) -> FileResult:
    """Migrate the data of ``jukebox.yaml`` in place to :data:`CURRENT_VERSION`"""
    result = FileResult(filename='')
    if not isinstance(data, dict):
        raise MigrationError("The configuration is not a YAML mapping")
    version = config_version(data)
    result.from_version = version
    if version > CURRENT_VERSION:
        # Written by a newer release (e.g. after a downgrade): leave it alone
        result.to_version = version
        return result
    for step in range(version, CURRENT_VERSION):
        JUKEBOX_STEPS[step](data, defaults or {}, result.changes)
    if version != CURRENT_VERSION or 'config_version' not in data:
        if 'config_version' in data:
            data['config_version'] = CURRENT_VERSION
        else:
            data.insert(0, 'config_version', CURRENT_VERSION,
                        comment='Used for the automatic migration on update. Do not change')
        result.changes.append(f"Set 'config_version' to {CURRENT_VERSION}")
    result.to_version = CURRENT_VERSION
    return result


# ---------------------------------------------------------------------------
# Migration steps for logger.yaml (idempotent)
# ---------------------------------------------------------------------------

def migrate_logger_data(data) -> FileResult:
    """Migrate the data of ``logger.yaml`` in place"""
    result = FileResult(filename='')
    if not isinstance(data, dict):
        raise MigrationError("The logger configuration is not a YAML mapping")
    # Audio events are logged by the audio backend for PipeWire (Jukebox 3.7)
    _rename(data, ('loggers', 'jb.pulse.event'), ('loggers', 'jb.audio.event'), result.changes)
    return result


# ---------------------------------------------------------------------------
# File handling
# ---------------------------------------------------------------------------

def _yaml() -> YAML:
    yaml = YAML(typ='rt')
    yaml.preserve_quotes = True
    return yaml


def _load(filename: str):
    try:
        with open(filename, 'r') as stream:
            return _yaml().load(stream)
    except Exception as e:
        raise MigrationError(f"Cannot read '{filename}': {e}") from e


def _backup(filename: str, suffix: str) -> str:
    backup = f"{filename}.{suffix}-{time.strftime('%Y%m%d-%H%M%S')}"
    shutil.copy2(filename, backup)
    return backup


def _write(filename: str, data) -> None:
    yaml = _yaml()
    jukebox.cfghandler._write_atomic(filename, lambda stream: yaml.dump(data, stream))


def migrate_jukebox_file(filename: str, default_file: Optional[str] = None, dry_run: bool = False) -> FileResult:
    """Migrate ``jukebox.yaml``; a copy of the old file is kept next to it"""
    if default_file is None:
        default_file = os.path.join(DEFAULT_SETTINGS_DIR, 'jukebox.default.yaml')
    data = _load(filename)
    defaults = _load(default_file) if os.path.isfile(default_file) else {}
    result = migrate_jukebox_data(data, defaults)
    result.filename = filename
    if result.changed and not dry_run:
        result.backup = _backup(filename, f"bak-v{result.from_version}")
        _write(filename, data)
    return result


def migrate_logger_file(filename: str, dry_run: bool = False) -> FileResult:
    """Migrate ``logger.yaml``; a copy of the old file is kept next to it"""
    data = _load(filename)
    result = migrate_logger_data(data)
    result.filename = filename
    if result.changed and not dry_run:
        result.backup = _backup(filename, 'bak')
        _write(filename, data)
    return result


def migrate_settings(jukebox_file: str, logger_file: Optional[str] = None,
                     default_file: Optional[str] = None, dry_run: bool = False) -> List[FileResult]:
    """Migrate all configuration files that exist"""
    results = []
    if os.path.isfile(jukebox_file):
        results.append(migrate_jukebox_file(jukebox_file, default_file, dry_run))
    if logger_file and os.path.isfile(logger_file):
        results.append(migrate_logger_file(logger_file, dry_run))
    return results


def describe(results: List[FileResult]) -> List[str]:
    """Human-readable summary of a migration"""
    lines = []
    for result in results:
        if not result.changed:
            continue
        title = f"Migrated '{result.filename}'"
        if result.from_version is not None and result.from_version != result.to_version:
            title += f" from version {result.from_version} to {result.to_version}"
        lines.append(title)
        lines.extend(f"  - {change}" for change in result.changes)
        if result.backup:
            lines.append(f"  Previous version saved as '{result.backup}'")
    return lines
