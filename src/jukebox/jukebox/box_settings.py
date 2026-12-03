"""
Settings of jukebox.yaml that can be changed through the RPC (and thus the Web App)

Only the options listed in :data:`SETTINGS` can be changed. Every value is checked
before it is written, and jukebox.yaml is saved right away.

Some options are read by the Jukebox each time they are used (e.g. the jingle volume).
Others are only read at start-up: changing them requires a restart of the Jukebox service.
"""

import logging
import threading
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger('jb.box_settings')

#: Languages offered for speech output (espeak / espeak-ng voices)
SPEECH_LANGUAGES = ('de', 'en', 'en-us', 'fr', 'es', 'it', 'nl', 'pl', 'pt', 'sv', 'da', 'nb', 'fi', 'cs', 'tr')


@dataclass(frozen=True)
class Setting:
    """One changeable option of jukebox.yaml"""
    path: Tuple[str, ...]
    kind: str  # 'bool', 'int' or 'choice'
    default: Any
    restart: bool = False
    minimum: Optional[int] = None
    maximum: Optional[int] = None
    nullable: bool = False
    choices: Tuple[str, ...] = ()


#: The options that can be changed, by key (the dotted path in jukebox.yaml)
SETTINGS: Dict[str, Setting] = {'.'.join(s.path): s for s in (
    # Read at start-up, so takes effect on the next start without a restart now
    Setting(('pulse', 'startup_volume'), 'int', None, minimum=0, maximum=100, nullable=True),
    Setting(('jingle', 'volume'), 'int', None, minimum=0, maximum=100, nullable=True),
    Setting(('jingle', 'play_startup_sound'), 'bool', True),
    Setting(('jingle', 'play_shutdown_sound'), 'bool', True),
    Setting(('speaking_text', 'lang'), 'choice', 'en', choices=SPEECH_LANGUAGES),
    Setting(('playermpd', 'end_of_playlist_next_action'), 'choice', 'none',
            restart=True, choices=('none', 'rewind', 'stop')),
    Setting(('pulse', 'toggle_on_connect'), 'bool', True, restart=True),
    Setting(('bluetooth_audio_buttons', 'enable'), 'bool', True, restart=True),
    Setting(('host', 'wlan_power', 'disable_power_down'), 'bool', True, restart=True),
)}

_restart_lock = threading.Lock()
#: Keys changed since the start of the Jukebox that only take effect after a restart
_restart_required = set()


class SettingError(ValueError):
    pass


def _validate(setting: Setting, value):
    if value is None:
        if setting.nullable:
            return None
        raise SettingError('A value is required')
    if setting.kind == 'bool':
        if not isinstance(value, bool):
            raise SettingError('Must be true or false')
        return value
    if setting.kind == 'int':
        # bool is a subclass of int: do not accept true/false as a number
        if isinstance(value, bool) or not isinstance(value, (int, float)) or int(value) != value:
            raise SettingError('Must be a whole number')
        value = int(value)
        if setting.minimum is not None and value < setting.minimum:
            raise SettingError(f'Must be at least {setting.minimum}')
        if setting.maximum is not None and value > setting.maximum:
            raise SettingError(f'Must be at most {setting.maximum}')
        return value
    if setting.kind == 'choice':
        if not isinstance(value, str) or value.lower() not in setting.choices:
            raise SettingError(f"Must be one of {', '.join(setting.choices)}")
        return value.lower()
    raise SettingError(f'Unknown setting type {setting.kind}')


def _current(cfg, setting: Setting):
    value = cfg.getn(*setting.path, default=setting.default)
    try:
        return _validate(setting, value)
    except SettingError:
        # Show the default for values the Web App cannot represent; the Jukebox does the same
        return setting.default


def get_settings(cfg) -> dict:
    """Current values of all changeable settings, and the settings that wait for a restart"""
    with _restart_lock:
        restart_required = sorted(_restart_required)
    return {
        'values': {key: _current(cfg, setting) for key, setting in SETTINGS.items()},
        'restart': sorted(key for key, setting in SETTINGS.items() if setting.restart),
        'restart_required': restart_required,
        'choices': {key: list(setting.choices) for key, setting in SETTINGS.items() if setting.choices},
    }


def set_setting(cfg, key: str, value) -> dict:
    """Check and store one setting in jukebox.yaml

    :return: ``{'key', 'value', 'restart_required'}``; *restart_required* is true if the
        Jukebox must be restarted for the change to take effect
    :raises KeyError: for a key that cannot be changed
    :raises SettingError: for an invalid value
    """
    setting = SETTINGS.get(key)
    if setting is None:
        raise KeyError(f"Setting '{key}' cannot be changed")
    value = _validate(setting, value)
    with cfg:
        changed = cfg.getn(*setting.path, default=setting.default) != value
        cfg.setn(*setting.path, value=value)
        # Save right away: otherwise the change is only stored on a clean shutdown
        cfg.save(only_if_changed=True)
    if changed:
        logger.info(f"Setting {key} changed to {value!r}")
        if setting.restart:
            with _restart_lock:
                _restart_required.add(key)
    with _restart_lock:
        restart_required = key in _restart_required
    return {'key': key, 'value': value, 'restart_required': restart_required}
