import json
import os
from pathlib import Path

import pytest
from ruamel.yaml import YAML

import jukebox.v2import as v2import


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')


@pytest.fixture
def v2(tmp_path):
    """A Version 2 installation with folder cards, command cards, folder.conf files and settings"""
    root = tmp_path / 'v2'
    audio = root / 'shared' / 'audiofolders'
    for folder in ('Hoerspiel', 'Musik/Kinderlieder', 'Radio', 'SpotifyAlbum', 'Neu'):
        (audio / folder).mkdir(parents=True)
    write(audio / 'SpotifyAlbum' / 'spotify.txt', 'spotify:album:123\n')
    write(root / 'shared' / 'shortcuts' / '1111', 'Hoerspiel\n')
    write(root / 'shared' / 'shortcuts' / '2222', 'Musik/Kinderlieder/\n')
    write(root / 'shared' / 'shortcuts' / '3333', '3333')  # scanned, never assigned
    write(root / 'shared' / 'shortcuts' / '4444', 'Geloescht')  # folder no longer exists
    write(root / 'shared' / 'shortcuts' / '5555', 'Radio')  # also a command card
    write(root / 'shared' / 'shortcuts' / '6666', 'SpotifyAlbum')
    write(root / 'shared' / 'shortcuts' / '7777', 'Neu')
    write(root / 'shared' / 'shortcuts' / 'placeholder', '')
    write(root / 'settings' / 'rfid_trigger_play.conf', '\n'.join([
        '## Command cards',
        'CMDVOLUP="9001"',
        'CMDVOLDOWN="9002"',
        'CMDSTOP="5555"',
        'CMDMUTE="%CMDMUTE%"',
        'CMDVOL30="9003"',
        'CMDMAXVOL80="9004"',
        'STOPAFTER15="9005"',
        'SHUTDOWNAFTER60="9006"',
        'SHUTDOWNVOLUMEREDUCTION30="9007"',
        'CMDSHUFFLE="9008"',
        'TOGGLEWIFI="9009"',
        'CMDNEXT="9010"',
        'CMDPREV="9010"',
        'CMDSEEKFORW=""',
        '',
    ]))
    write(audio / 'Hoerspiel' / 'folder.conf', '\n'.join([
        'CURRENTFILENAME="Hoerspiel/02.mp3"',
        'ELAPSED="123.4"',
        'PLAYSTATUS="Stopped"',
        'RESUME="ON"',
        'SHUFFLE="OFF"',
        'LOOP="OFF"',
        'SINGLE="OFF"',
    ]))
    write(audio / 'Musik' / 'Kinderlieder' / 'folder.conf', 'RESUME="OFF"\nSHUFFLE="ON"\nLOOP="ON"\n'
                                                            'CURRENTFILENAME="Musik/Kinderlieder/a.mp3"\n')
    write(audio / 'Radio' / 'folder.conf', 'RESUME="OFF"\nSHUFFLE="OFF"\nLOOP="OFF"\nSINGLE="OFF"\n')
    write(root / 'settings' / 'Max_Volume_Limit', '80\n')
    write(root / 'settings' / 'Min_Volume_Limit', '10\n')
    write(root / 'settings' / 'Startup_Volume', '0\n')
    write(root / 'settings' / 'Audio_Volume_Change_Step', '5\n')
    write(root / 'settings' / 'Idle_Time_Before_Shutdown', '20\n')
    write(root / 'settings' / 'Second_Swipe', 'PAUSE\n')
    return v2import.V2Paths(root=str(root))


@pytest.fixture
def library(tmp_path):
    lib = tmp_path / 'music'
    for folder in ('Hoerspiel', 'Musik/Kinderlieder', 'Radio', 'SpotifyAlbum'):
        (lib / folder).mkdir(parents=True)
    write(lib / 'SpotifyAlbum' / 'spotify.txt', 'spotify:album:123\n')
    return str(lib)


@pytest.fixture
def plan(v2, library):
    return v2import.plan_import(v2, library)


def skipped(plan):
    return dict(plan.skipped)


def test_folder_cards_play_recursively(plan):
    assert plan.cards['1111'] == {'alias': 'play_card', 'kwargs': {'folder': 'Hoerspiel', 'recursive': True}}
    assert plan.cards['2222']['kwargs']['folder'] == 'Musik/Kinderlieder'


def test_unassigned_and_missing_folder_cards(plan):
    assert '3333' not in plan.cards
    assert '3333' not in skipped(plan)
    assert '4444' not in plan.cards
    assert 'does not exist' in skipped(plan)['4444']


def test_command_card_wins_over_folder_card(plan):
    assert plan.cards['5555'] == {'alias': 'stop'}
    assert 'command card' in skipped(plan)['5555']


def test_folder_only_in_v2_and_spotify_folders_are_noted(plan):
    notes = dict(plan.notes)
    assert plan.cards['7777']['kwargs']['folder'] == 'Neu'
    assert 'not in the Version 3 music library' in notes['7777']
    assert 'Spotify' in notes['6666']


def test_command_cards(plan):
    cards = plan.cards
    assert cards['9001'] == {'alias': 'change_volume', 'args': [5]}
    assert cards['9002'] == {'alias': 'change_volume', 'args': [-5]}
    assert cards['9003'] == {'alias': 'set_volume', 'args': [30]}
    assert cards['9004'] == {'alias': 'set_soft_max_volume', 'args': [80]}
    assert cards['9005'] == {'alias': 'timer_stop_player', 'kwargs': {'wait_seconds': 900}}
    assert cards['9006'] == {'alias': 'timer_shutdown', 'kwargs': {'wait_seconds': 3600}}
    assert cards['9007'] == {'alias': 'timer_fade_volume', 'kwargs': {'wait_seconds': 1800}}
    assert cards['9008'] == {'alias': 'shuffle', 'args': ['toggle']}
    assert cards['9010'] == {'alias': 'next_song'}
    assert 'already used' in skipped(plan)['9010']
    assert 'Wifi' in skipped(plan)['9009']
    assert '%CMDMUTE%' not in cards


@pytest.mark.parametrize('name', sorted(v2import.SIMPLE_COMMANDS) + ['CMDVOLUP', 'CMDVOL50', 'STOPAFTER5'])
def test_mapped_commands_use_known_aliases(name):
    from components.rpc_command_alias import cmd_alias_definitions
    entry = v2import.map_command(name)
    assert entry['alias'] in cmd_alias_definitions


def test_unknown_commands_are_not_mapped():
    assert v2import.map_command('CMDVOLX') is None
    assert v2import.map_command('RECORDSTOP') is None


def test_folder_settings(plan):
    assert plan.folders['Hoerspiel'] == {'RESUME': 'ON', 'SHUFFLE': 'OFF', 'LOOP': 'OFF', 'SINGLE': 'OFF',
                                         'CURRENTFILENAME': 'Hoerspiel/02.mp3', 'ELAPSED': '123.4'}
    # Without resume, the position is not imported
    assert plan.folders['Musik/Kinderlieder'] == {'RESUME': 'OFF', 'SHUFFLE': 'ON', 'LOOP': 'ON', 'SINGLE': 'OFF'}
    # All options off is the Version 3 default
    assert 'Radio' not in plan.folders


def test_global_settings(plan):
    assert plan.settings == {
        ('pulse', 'soft_max_volume'): 80,
        ('timers', 'idle_shutdown', 'timeout_sec'): 1200,
        ('playermpd', 'second_swipe_action', 'alias'): 'toggle',
    }
    assert 'Min_Volume_Limit' in skipped(plan)


@pytest.mark.parametrize('v2_value, v3_value', [('RE-PLAY', 'none'), ('PAUSE', 'toggle'),
                                                 ('SKIPNEXT', 'skip'), ('NOTHING', 'nothing')])
def test_second_swipe_values(v2, library, v2_value, v3_value):
    write(Path(v2.settings, 'Second_Swipe'), v2_value)
    plan = v2import.plan_import(v2, library)
    assert plan.settings[('playermpd', 'second_swipe_action', 'alias')] == v3_value


def test_not_a_v2_installation(tmp_path):
    with pytest.raises(FileNotFoundError):
        v2import.plan_import(v2import.V2Paths(root=str(tmp_path)), str(tmp_path))


def test_shell_vars(tmp_path):
    conf = tmp_path / 'folder.conf'
    write(conf, '# comment\nA="1"\nexport B=\'two words\'\nC=3\r\nnot a line\n')
    assert v2import.read_shell_vars(str(conf)) == {'A': '1', 'B': 'two words', 'C': '3'}


def test_format_plan(plan):
    report = v2import.format_plan(plan)
    assert '1111: play_card {"folder": "Hoerspiel", "recursive": true}' in report
    assert "Hoerspiel: resume, resumes at 'Hoerspiel/02.mp3'" in report
    assert 'pulse.soft_max_volume = 80' in report
    assert 'Not imported:' in report


# ---------------------------------------------------------------------------
# Applying
# ---------------------------------------------------------------------------


@pytest.fixture
def v3(tmp_path):
    settings = tmp_path / 'settings'
    write(settings / 'jukebox.yaml', '\n'.join([
        'pulse:',
        '  # Startup volume comment',
        '  startup_volume: 40',
        '  soft_max_volume: 70',
        'playermpd:',
        '  second_swipe_action:',
        '    alias: none',
        '',
    ]))
    write(settings / 'cards.yaml', "'1111':\n  alias: pause\n")
    write(settings / 'music_player_status.json', json.dumps({
        'player_status': {'last_played_folder': 'Radio'},
        'audio_folder_status': {'Hoerspiel': {'RESUME': 'OFF', 'SHUFFLE': 'OFF', 'LOOP': 'OFF', 'SINGLE': 'OFF'}},
    }))
    return v2import.V3Files(jukebox_yaml=str(settings / 'jukebox.yaml'),
                            cards_yaml=str(settings / 'cards.yaml'),
                            player_status=str(settings / 'music_player_status.json'))


def load_yaml(filename):
    with open(filename) as f:
        return YAML(typ='safe').load(f)


def load_json(filename):
    with open(filename) as f:
        return json.load(f)


def test_apply_keeps_existing_entries(plan, v3):
    result = v2import.apply_import(plan, v3)
    cards = load_yaml(v3.cards_yaml)
    assert cards['1111'] == {'alias': 'pause'}
    assert cards['2222']['alias'] == 'play_card'
    assert cards['9005'] == {'alias': 'timer_stop_player', 'kwargs': {'wait_seconds': 900}}
    assert 'card 1111' in result['kept']
    assert 'folder Hoerspiel' in result['kept']

    status = load_json(v3.player_status)
    assert status['player_status'] == {'last_played_folder': 'Radio'}
    assert status['audio_folder_status']['Hoerspiel']['RESUME'] == 'OFF'
    assert status['audio_folder_status']['Musik/Kinderlieder']['SHUFFLE'] == 'ON'


def test_apply_settings_keeps_comments(plan, v3):
    result = v2import.apply_import(plan, v3)
    with open(v3.jukebox_yaml) as f:
        text = f.read()
    assert '# Startup volume comment' in text
    config = load_yaml(v3.jukebox_yaml)
    assert config['pulse'] == {'startup_volume': 40, 'soft_max_volume': 80}
    assert config['timers']['idle_shutdown']['timeout_sec'] == 1200
    assert config['playermpd']['second_swipe_action']['alias'] == 'toggle'
    assert sorted(result['settings']) == ['playermpd.second_swipe_action.alias', 'pulse.soft_max_volume',
                                          'timers.idle_shutdown.timeout_sec']


def test_apply_overwrite(plan, v3):
    v2import.apply_import(plan, v3, overwrite=True)
    assert load_yaml(v3.cards_yaml)['1111']['alias'] == 'play_card'
    status = load_json(v3.player_status)
    assert status['audio_folder_status']['Hoerspiel']['CURRENTFILENAME'] == 'Hoerspiel/02.mp3'


def test_apply_makes_backups(plan, v3):
    with open(v3.cards_yaml) as f:
        original = f.read()
    result = v2import.apply_import(plan, v3)
    assert len(result['backups']) == 3
    card_backup = [b for b in result['backups'] if 'cards.yaml' in b][0]
    with open(card_backup) as f:
        assert f.read() == original


def test_apply_twice_changes_nothing(plan, v3):
    v2import.apply_import(plan, v3)
    result = v2import.apply_import(plan, v3)
    assert result['cards'] == [] and result['folders'] == [] and result['settings'] == []
    assert result['backups'] == []


def test_apply_numeric_card_keys(plan, v3):
    write(Path(v3.cards_yaml), "1111:\n  alias: pause\n")
    v2import.apply_import(plan, v3, overwrite=True)
    cards = load_yaml(v3.cards_yaml)
    assert 1111 not in cards
    assert cards['1111']['alias'] == 'play_card'


def test_apply_without_existing_files(plan, tmp_path):
    files = v2import.V3Files(jukebox_yaml=str(tmp_path / 'new' / 'jukebox.yaml'),
                             cards_yaml=str(tmp_path / 'new' / 'cards.yaml'),
                             player_status=str(tmp_path / 'new' / 'status.json'))
    os.makedirs(tmp_path / 'new')
    result = v2import.apply_import(plan, files)
    assert result['backups'] == []
    assert load_yaml(files.cards_yaml)['1111']['alias'] == 'play_card'
    assert load_json(files.player_status)['audio_folder_status']['Hoerspiel']['RESUME'] == 'ON'
