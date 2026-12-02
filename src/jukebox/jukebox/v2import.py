"""
Import the data of a Version 2 installation (Phoniebox 2.x) into Version 3

What is imported:

- Folder cards from ``shared/shortcuts/<card ID>`` as ``play_card`` (recursive, like Version 2)
- Command cards from ``settings/rfid_trigger_play.conf``, mapped to Version 3 commands
- Folder options and resume positions from ``folder.conf`` in each audio folder
- Global settings: maximum and startup volume, idle shutdown, second swipe

The import never deletes anything. Existing Version 3 cards and folder settings are kept unless
``overwrite`` is set. Everything that cannot be imported is listed in the report.

The functions here only read the Version 2 data and compute changes. Writing is done by
:func:`apply_import`, see ``run_import_v2.py`` for the command line tool.
"""
import json
import logging
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger('jb.v2import')

#: Version 2 placeholder for unused command cards, e.g. ``CMDSTOP="%CMDSTOP%"``
_UNSET_RE = re.compile(r'^%[A-Z0-9_]+%$')
_SHELL_VAR_RE = re.compile(r'^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$')

#: Command cards without timer that map to a fixed Version 3 command (alias, args)
SIMPLE_COMMANDS = {
    'CMDSTOP': ('stop', None),
    'CMDMUTE': ('toggle_mute', None),
    'CMDNEXT': ('next_song', None),
    'CMDPREV': ('prev_song', None),
    'CMDRANDCARD': ('play_random_card', None),
    'CMDRANDFOLD': ('play_random_folder', None),
    'CMDRANDTRACK': ('play_random_track', None),
    'CMDREWIND': ('rewind', None),
    'CMDSEEKFORW': ('seek_forward', None),
    'CMDSEEKBACK': ('seek_back', None),
    'CMDPAUSE': ('pause', None),
    'CMDPLAY': ('play', None),
    'CMDSHUFFLE': ('shuffle', ['toggle']),
    # Version 3 has one output switch for the secondary output, which is usually the Bluetooth headset
    'CMDSWITCHAUDIOIFACE': ('toggle_output', None),
    'CMDBLUETOOTHTOGGLE': ('toggle_output', None),
    'CMDSHUTDOWN': ('shutdown', None),
    'CMDREBOOT': ('reboot', None),
    'CMDREADWIFIIP': ('say_my_ip', None),
    'SYNCSHAREDFULL': ('sync_rfidcards_all', None),
    'SYNCSHAREDONRFIDSCANTOGGLE': ('sync_rfidcards_change_on_rfid_scan', ['toggle']),
}

#: Command cards with a number in the name: prefix -> (alias, function of the number to the args)
NUMBERED_COMMANDS = [
    ('CMDMAXVOL', 'set_soft_max_volume', lambda n: [n]),
    ('CMDVOL', 'set_volume', lambda n: [n]),
    ('STOPAFTER', 'timer_stop_player', lambda n: {'wait_seconds': n * 60}),
    ('SHUTDOWNVOLUMEREDUCTION', 'timer_fade_volume', lambda n: {'wait_seconds': n * 60}),
    ('SHUTDOWNAFTER', 'timer_shutdown', lambda n: {'wait_seconds': n * 60}),
]

#: Version 2 command cards that have no Version 3 equivalent (yet)
UNSUPPORTED_COMMANDS = {
    'CMDPLAYCUSTOMPLS': 'custom playlists do not exist in Version 3',
    'ENABLEWIFI': 'Wifi control is not available in Version 3 yet',
    'DISABLEWIFI': 'Wifi control is not available in Version 3 yet',
    'TOGGLEWIFI': 'Wifi control is not available in Version 3 yet',
    'RECORDSTART10': 'recording is not available in Version 3 yet',
    'RECORDSTART60': 'recording is not available in Version 3 yet',
    'RECORDSTART600': 'recording is not available in Version 3 yet',
    'RECORDSTOP': 'recording is not available in Version 3 yet',
    'RECORDPLAYBACKLATEST': 'recording is not available in Version 3 yet',
}

#: Version 2 second swipe settings (settings/Second_Swipe) -> Version 3 second swipe action
SECOND_SWIPE = {
    'RE-PLAY': 'none',
    'PAUSE': 'toggle',
    'SKIPNEXT': 'skip',
    'NOTHING': 'nothing',
}

FOLDER_OPTION_KEYS = ('RESUME', 'SHUFFLE', 'LOOP', 'SINGLE')

#: Audio folders with this file need the Spotify backend
SPOTIFY_FILE = 'spotify.txt'


@dataclass
class ImportPlan:
    """What the import would change, and what it cannot import"""
    #: Card ID -> Version 3 card entry
    cards: Dict[str, dict] = field(default_factory=dict)
    #: Folder (relative to the music library) -> folder status (options and resume position)
    folders: Dict[str, dict] = field(default_factory=dict)
    #: Config path (tuple of keys in jukebox.yaml) -> value
    settings: Dict[Tuple[str, ...], object] = field(default_factory=dict)
    #: Human readable notes: (card ID or setting, message)
    notes: List[Tuple[str, str]] = field(default_factory=list)
    #: Things that were not imported: (card ID or setting, reason)
    skipped: List[Tuple[str, str]] = field(default_factory=list)

    def note(self, what, message):
        self.notes.append((what, message))

    def skip(self, what, reason):
        self.skipped.append((what, reason))


@dataclass
class V2Paths:
    """Locations of a Version 2 installation (e.g. the SD card of the old box, mounted elsewhere)"""
    root: str
    audiofolders: Optional[str] = None

    @property
    def settings(self):
        return os.path.join(self.root, 'settings')

    @property
    def shortcuts(self):
        return os.path.join(self.root, 'shared', 'shortcuts')

    @property
    def audio(self):
        return self.audiofolders or os.path.join(self.root, 'shared', 'audiofolders')


def read_shell_vars(filename: str) -> Dict[str, str]:
    """Read ``KEY="value"`` lines as written by Version 2 (folder.conf, rfid_trigger_play.conf)"""
    values = {}
    with open(filename, encoding='utf-8', errors='replace') as f:
        for line in f:
            if line.lstrip().startswith('#'):
                continue
            match = _SHELL_VAR_RE.match(line.rstrip('\r\n'))
            if not match:
                continue
            key, value = match.groups()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
                value = value[1:-1]
            values[key] = value
    return values


def read_setting(paths: V2Paths, name: str) -> Optional[str]:
    """Read a single value setting file of Version 2 (e.g. settings/Max_Volume_Limit)"""
    try:
        with open(os.path.join(paths.settings, name), encoding='utf-8', errors='replace') as f:
            value = f.read().strip()
    except OSError:
        return None
    return value or None


def _int_setting(paths: V2Paths, name: str) -> Optional[int]:
    value = read_setting(paths, name)
    if value is None:
        return None
    try:
        return int(float(value))
    except ValueError:
        return None


def map_command(name: str, volume_step: int = 3) -> Optional[dict]:
    """Map a Version 2 command card variable to a Version 3 card entry, or None if there is none"""
    if name == 'CMDVOLUP':
        return {'alias': 'change_volume', 'args': [volume_step]}
    if name == 'CMDVOLDOWN':
        return {'alias': 'change_volume', 'args': [-volume_step]}
    if name in SIMPLE_COMMANDS:
        alias, args = SIMPLE_COMMANDS[name]
        entry = {'alias': alias}
        if args is not None:
            entry['args'] = list(args)
        return entry
    for prefix, alias, make_args in NUMBERED_COMMANDS:
        suffix = name[len(prefix):]
        if name.startswith(prefix) and suffix.isdigit():
            args = make_args(int(suffix))
            key = 'kwargs' if isinstance(args, dict) else 'args'
            return {'alias': alias, key: args}
    return None


def _card_ids(value: str) -> List[str]:
    """A Version 2 command variable holds one card ID. Be lenient with spaces and commas."""
    return [part for part in re.split(r'[\s,]+', value) if part]


def plan_command_cards(paths: V2Paths, plan: ImportPlan, volume_step: int) -> None:
    conf = os.path.join(paths.settings, 'rfid_trigger_play.conf')
    if not os.path.isfile(conf):
        plan.note('rfid_trigger_play.conf', 'not found, no command cards to import')
        return
    for name, value in read_shell_vars(conf).items():
        if not value or _UNSET_RE.match(value):
            continue
        for card_id in _card_ids(value):
            entry = map_command(name, volume_step)
            if entry is None:
                plan.skip(card_id, f"command card {name}: "
                                   f"{UNSUPPORTED_COMMANDS.get(name, 'no matching Version 3 command')}")
                continue
            if card_id in plan.cards:
                plan.skip(card_id, f"command card {name}: card is already used for "
                                   f"{plan.cards[card_id]['alias']}")
                continue
            plan.cards[card_id] = entry


def plan_folder_cards(paths: V2Paths, plan: ImportPlan, library: str) -> None:
    if not os.path.isdir(paths.shortcuts):
        plan.note('shared/shortcuts', 'not found, no folder cards to import')
        return
    for card_id in sorted(os.listdir(paths.shortcuts)):
        filename = os.path.join(paths.shortcuts, card_id)
        if card_id.startswith('.') or not os.path.isfile(filename):
            continue
        with open(filename, encoding='utf-8', errors='replace') as f:
            lines = [line.strip() for line in f if line.strip()]
        folder = lines[0].strip('/') if lines else ''
        if not folder or folder == card_id:
            # Version 2 writes the card ID itself for cards that were scanned but never assigned
            continue
        if card_id in plan.cards:
            # Version 2 checks command cards first, so this card never played the folder
            plan.skip(card_id, f"folder card '{folder}': card is a command card "
                               f"({plan.cards[card_id]['alias']})")
            continue
        in_v2 = os.path.isdir(os.path.join(paths.audio, folder))
        in_v3 = os.path.isdir(os.path.join(library, folder))
        if not in_v2 and not in_v3:
            plan.skip(card_id, f"folder card '{folder}': folder does not exist")
            continue
        plan.cards[card_id] = {'alias': 'play_card', 'kwargs': {'folder': folder, 'recursive': True}}
        if not in_v3:
            plan.note(card_id, f"folder '{folder}' is not in the Version 3 music library yet, copy it")
        folder_path = os.path.join(library if in_v3 else paths.audio, folder)
        if os.path.isfile(os.path.join(folder_path, SPOTIFY_FILE)):
            plan.note(card_id, f"folder '{folder}' is a Spotify folder, it plays once Spotify is set up")


def plan_folder_settings(paths: V2Paths, plan: ImportPlan) -> None:
    if not os.path.isdir(paths.audio):
        plan.note('audiofolders', f"'{paths.audio}' not found, no folder settings to import")
        return
    for directory, subdirs, files in os.walk(paths.audio, followlinks=True):
        subdirs[:] = sorted(d for d in subdirs if not d.startswith('.'))
        if 'folder.conf' not in files:
            continue
        folder = os.path.relpath(directory, paths.audio)
        if folder == '.':
            continue
        try:
            conf = read_shell_vars(os.path.join(directory, 'folder.conf'))
        except OSError as e:
            plan.skip(folder, f"folder.conf cannot be read: {e}")
            continue
        status = {key: 'ON' for key in FOLDER_OPTION_KEYS if conf.get(key, '').upper() == 'ON'}
        status.update({key: 'OFF' for key in FOLDER_OPTION_KEYS if key not in status})
        if status['RESUME'] == 'ON' and conf.get('CURRENTFILENAME'):
            status['CURRENTFILENAME'] = conf['CURRENTFILENAME']
            try:
                status['ELAPSED'] = str(max(0.0, float(conf.get('ELAPSED') or 0)))
            except ValueError:
                status['ELAPSED'] = '0.0'
        if all(status.get(key) == 'OFF' for key in FOLDER_OPTION_KEYS):
            # Same as the Version 3 default, nothing to import
            continue
        plan.folders[folder] = status


def plan_global_settings(paths: V2Paths, plan: ImportPlan) -> None:
    max_volume = _int_setting(paths, 'Max_Volume_Limit')
    if max_volume is not None and 0 < max_volume <= 100:
        plan.settings[('pulse', 'soft_max_volume')] = max_volume

    startup_volume = _int_setting(paths, 'Startup_Volume')
    if startup_volume is not None and 0 < startup_volume <= 100:
        plan.settings[('pulse', 'startup_volume')] = startup_volume

    idle_minutes = _int_setting(paths, 'Idle_Time_Before_Shutdown')
    if idle_minutes is not None and idle_minutes > 0:
        plan.settings[('timers', 'idle_shutdown', 'timeout_sec')] = idle_minutes * 60

    second_swipe = read_setting(paths, 'Second_Swipe')
    if second_swipe is not None:
        action = SECOND_SWIPE.get(second_swipe.upper())
        if action is None:
            plan.skip('Second_Swipe', f"unknown value '{second_swipe}'")
        else:
            plan.settings[('playermpd', 'second_swipe_action', 'alias')] = action

    if _int_setting(paths, 'Min_Volume_Limit'):
        plan.skip('Min_Volume_Limit', 'Version 3 has no minimum volume')


def plan_import(paths: V2Paths, library: str) -> ImportPlan:
    """Read a Version 2 installation and compute what to import

    :param paths: Locations of the Version 2 data
    :param library: Version 3 music library (absolute path)
    """
    plan = ImportPlan()
    if not os.path.isdir(paths.settings) and not os.path.isdir(paths.shortcuts):
        raise FileNotFoundError(f"'{paths.root}' does not look like a Version 2 installation "
                                f"(neither settings/ nor shared/shortcuts/ found)")
    volume_step = _int_setting(paths, 'Audio_Volume_Change_Step') or 3
    plan_command_cards(paths, plan, volume_step)
    plan_folder_cards(paths, plan, library)
    plan_folder_settings(paths, plan)
    plan_global_settings(paths, plan)
    return plan


# ---------------------------------------------------------------------------
# Applying the plan
# ---------------------------------------------------------------------------


@dataclass
class V3Files:
    """Version 3 files the import writes to"""
    jukebox_yaml: str
    cards_yaml: str
    player_status: str


def _backup(filename: str, stamp: str) -> Optional[str]:
    if not os.path.exists(filename):
        return None
    backup = f"{filename}.before-v2-import-{stamp}"
    shutil.copy2(filename, backup)
    return backup


def _get_path(data, keys):
    for key in keys:
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data


def _set_path(data, keys, value):
    for key in keys[:-1]:
        if not isinstance(data.get(key), dict):
            data[key] = {}
        data = data[key]
    data[keys[-1]] = value


class _Writer:
    """Loads and writes the Version 3 files, keeping a backup of each file it changes"""

    def __init__(self):
        from ruamel.yaml import YAML
        self.yaml = YAML(typ='rt')
        self.stamp = time.strftime('%Y%m%d-%H%M%S')
        self.backups = []

    def load_yaml(self, filename):
        if not os.path.exists(filename):
            return {}
        with open(filename) as stream:
            return self.yaml.load(stream) or {}

    def backup(self, filename):
        backup = _backup(filename, self.stamp)
        if backup:
            self.backups.append(backup)

    def write_yaml(self, filename, data):
        import jukebox.cfghandler as cfghandler
        self.backup(filename)
        cfghandler._write_atomic(filename, lambda stream: self.yaml.dump(data, stream))


def _apply_cards(plan, files, overwrite, writer, result):
    cards = writer.load_yaml(files.cards_yaml)
    for card_id, entry in plan.cards.items():
        # Hand edited files may contain unquoted numeric card IDs, which YAML reads as numbers
        existing = [key for key in cards if str(key) == card_id]
        if existing and not overwrite:
            result['kept'].append(f"card {card_id}")
            continue
        for key in existing:
            del cards[key]
        cards[card_id] = entry
        result['cards'].append(card_id)
    if result['cards']:
        writer.write_yaml(files.cards_yaml, cards)


def _apply_settings(plan, files, writer, result):
    config = writer.load_yaml(files.jukebox_yaml)
    for keys, value in plan.settings.items():
        if _get_path(config, keys) != value:
            _set_path(config, keys, value)
            result['settings'].append('.'.join(keys))
    if result['settings']:
        writer.write_yaml(files.jukebox_yaml, config)


def _apply_folders(plan, files, overwrite, writer, result):
    from jukebox.NvManager import nv_dict

    existed = os.path.exists(files.player_status)
    status = nv_dict(files.player_status)
    status.setdefault('player_status', {})
    folders = status.setdefault('audio_folder_status', {})
    for folder, folder_status in plan.folders.items():
        if folder in folders and not overwrite:
            result['kept'].append(f"folder {folder}")
            continue
        folders[folder] = dict(folder_status)
        result['folders'].append(folder)
    if result['folders']:
        if existed:
            writer.backup(files.player_status)
        status.save_to_json()


def apply_import(plan: ImportPlan, files: V3Files, overwrite: bool = False) -> Dict[str, list]:
    """Write the plan into the Version 3 files. The Jukebox must not run meanwhile.

    Existing cards, folder settings and the backups are reported in the result:
    ``{'cards': [...], 'folders': [...], 'settings': [...], 'kept': [...], 'backups': [...]}``
    """
    writer = _Writer()
    result = {'cards': [], 'folders': [], 'settings': [], 'kept': [], 'backups': writer.backups}
    if plan.cards:
        _apply_cards(plan, files, overwrite, writer, result)
    if plan.settings:
        _apply_settings(plan, files, writer, result)
    if plan.folders:
        _apply_folders(plan, files, overwrite, writer, result)
    return result


def format_plan(plan: ImportPlan) -> str:
    """Readable report of the plan"""
    lines = [f"Cards: {len(plan.cards)}"]
    for card_id, entry in sorted(plan.cards.items()):
        details = entry.get('kwargs', entry.get('args', ''))
        lines.append(f"  {card_id}: {entry['alias']} {json.dumps(details, ensure_ascii=False) if details else ''}".rstrip())
    lines.append(f"Folder settings: {len(plan.folders)}")
    for folder, status in sorted(plan.folders.items()):
        options = ', '.join(key.lower() for key in FOLDER_OPTION_KEYS if status.get(key) == 'ON')
        resume = f", resumes at '{status['CURRENTFILENAME']}'" if status.get('CURRENTFILENAME') else ''
        lines.append(f"  {folder}: {options}{resume}")
    lines.append(f"Settings: {len(plan.settings)}")
    for keys, value in plan.settings.items():
        lines.append(f"  {'.'.join(keys)} = {value}")
    if plan.notes:
        lines.append("Notes:")
        lines.extend(f"  {what}: {message}" for what, message in plan.notes)
    if plan.skipped:
        lines.append(f"Not imported: {len(plan.skipped)}")
        lines.extend(f"  {what}: {reason}" for what, reason in plan.skipped)
    return '\n'.join(lines)
