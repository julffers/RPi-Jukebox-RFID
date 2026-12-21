import json
import os

import pytest
from ruamel.yaml import YAML

import jukebox.config_migration as cm

HERE = os.path.dirname(os.path.realpath(__file__))
DEFAULTS = os.path.abspath(os.path.join(HERE, '../../resources/default-settings'))
JUKEBOX_V3_6 = os.path.join(HERE, 'jukebox_v3_6.yaml')
LOGGER_V3_6 = os.path.join(HERE, 'logger_v3_6.yaml')


def load(filename):
    with open(filename) as stream:
        return YAML(typ='rt').load(stream)


def plain(data):
    return json.loads(json.dumps(data))


@pytest.fixture
def defaults():
    return load(os.path.join(DEFAULTS, 'jukebox.default.yaml'))


def test_current_defaults_have_current_version(defaults):
    assert defaults['config_version'] == cm.CURRENT_VERSION


def test_migrating_3_6_defaults_gives_current_defaults(defaults):
    data = load(JUKEBOX_V3_6)
    result = cm.migrate_jukebox_data(data, defaults)
    assert result.from_version == 1
    assert result.to_version == cm.CURRENT_VERSION
    assert plain(data) == plain(defaults)


def test_3_6_migration_steps(defaults):
    data = load(JUKEBOX_V3_6)
    cm.migrate_jukebox_data(data, defaults)
    assert data['modules']['named']['player'] == 'player.plugin'
    assert data['api']['port'] == 5556
    assert 'rpc' not in data
    assert 'publishing' not in data
    assert 'volume_fade_out' not in data['timers']
    assert data['timers']['volume_fadeout']['default_timeout_sec'] == 600
    assert data['players']['spotify']['enabled'] is False
    assert data['logging']['debug'] is False
    assert data['jingle']['play_startup_sound'] is True


def test_user_values_are_kept(defaults):
    data = load(JUKEBOX_V3_6)
    data['rpc']['websocket_port'] = 6000
    data['pulse']['soft_max_volume'] = 55
    data['system']['box_name'] = 'Annas Box'
    data['modules']['named']['player'] = 'my.player'
    # Removed on purpose: keep the volume after start
    del data['pulse']['startup_volume']
    cm.migrate_jukebox_data(data, defaults)
    assert data['api']['port'] == 6000
    assert data['pulse']['soft_max_volume'] == 55
    assert data['system']['box_name'] == 'Annas Box'
    assert data['modules']['named']['player'] == 'my.player'
    assert 'startup_volume' not in data['pulse']


def test_existing_new_keys_are_not_overwritten(defaults):
    data = load(JUKEBOX_V3_6)
    data['api'] = {'bind_address': '0.0.0.0', 'port': 8000}
    data['players'] = {'spotify': {'enabled': True, 'client_id': 'abc'}}
    cm.migrate_jukebox_data(data, defaults)
    assert data['api'] == {'bind_address': '0.0.0.0', 'port': 8000}
    assert data['players']['spotify'] == {'enabled': True, 'client_id': 'abc'}


def test_zeromq_settings_of_version_2_are_removed(defaults):
    data = plain(defaults)
    data['config_version'] = 2
    data['rpc'] = {'bind_address': '127.0.0.1', 'tcp_port': 5555}
    data['publishing'] = {'bind_address': '127.0.0.1', 'tcp_port': 5558, 'custom': 1}
    cm.migrate_jukebox_data(data, defaults)
    assert 'rpc' not in data
    assert data['publishing'] == {'custom': 1}
    assert data['config_version'] == 3


def test_migration_works_without_defaults():
    data = load(JUKEBOX_V3_6)
    cm.migrate_jukebox_data(data, {})
    assert data['api'] == {'bind_address': '127.0.0.1', 'port': 5556}
    assert data['logging']['debug'] is False
    assert data['config_version'] == cm.CURRENT_VERSION


def test_current_config_is_unchanged(defaults):
    data = load(os.path.join(DEFAULTS, 'jukebox.default.yaml'))
    result = cm.migrate_jukebox_data(data, defaults)
    assert not result.changed


def test_newer_config_is_left_alone(defaults):
    data = load(JUKEBOX_V3_6)
    data['config_version'] = cm.CURRENT_VERSION + 1
    before = plain(data)
    result = cm.migrate_jukebox_data(data, defaults)
    assert not result.changed
    assert plain(data) == before


@pytest.mark.parametrize('version', [0, 'two', True, -1])
def test_invalid_version_is_rejected(defaults, version):
    data = load(JUKEBOX_V3_6)
    data['config_version'] = version
    with pytest.raises(cm.MigrationError):
        cm.migrate_jukebox_data(data, defaults)


def test_non_mapping_is_rejected(defaults):
    with pytest.raises(cm.MigrationError):
        cm.migrate_jukebox_data(['a', 'b'], defaults)


def test_logger_migration():
    data = load(LOGGER_V3_6)
    result = cm.migrate_logger_data(data)
    assert result.changes == ["Renamed 'loggers.jb.pulse.event' to 'loggers.jb.audio.event'"]
    assert 'jb.pulse.event' not in data['loggers']
    assert data['loggers']['jb.audio.event']['level'] == 'WARNING'
    assert not cm.migrate_logger_data(data).changed


def test_logger_migration_keeps_existing_new_key():
    data = {'loggers': {'jb.pulse.event': {'level': 'DEBUG'}, 'jb.audio.event': {'level': 'ERROR'}}}
    cm.migrate_logger_data(data)
    assert data['loggers'] == {'jb.audio.event': {'level': 'ERROR'}}


@pytest.fixture
def settings(tmp_path):
    jukebox_file = tmp_path / 'jukebox.yaml'
    logger_file = tmp_path / 'logger.yaml'
    jukebox_file.write_text(open(JUKEBOX_V3_6).read())
    logger_file.write_text(open(LOGGER_V3_6).read())
    return tmp_path, str(jukebox_file), str(logger_file)


def test_files_are_migrated_with_backup(settings):
    tmp_path, jukebox_file, logger_file = settings
    original = open(jukebox_file).read()
    results = cm.migrate_settings(jukebox_file, logger_file)
    assert [r.changed for r in results] == [True, True]
    assert load(jukebox_file)['config_version'] == cm.CURRENT_VERSION
    assert 'jb.audio.event' in load(logger_file)['loggers']
    backup = results[0].backup
    assert os.path.basename(backup).startswith('jukebox.yaml.bak-v1-')
    assert open(backup).read() == original
    # Comments survive
    assert '# Reset system volume to this level after start' in open(jukebox_file).read()
    # Second run: nothing to do, no further backups
    assert not any(r.changed for r in cm.migrate_settings(jukebox_file, logger_file))
    assert len(list(tmp_path.glob('*.bak*'))) == 2


def test_dry_run_writes_nothing(settings):
    tmp_path, jukebox_file, logger_file = settings
    original = open(jukebox_file).read()
    results = cm.migrate_settings(jukebox_file, logger_file, dry_run=True)
    assert all(r.changed for r in results)
    assert open(jukebox_file).read() == original
    assert not list(tmp_path.glob('*.bak*'))


def test_missing_files_are_skipped(tmp_path):
    assert cm.migrate_settings(str(tmp_path / 'jukebox.yaml'), str(tmp_path / 'logger.yaml')) == []


def test_broken_yaml_raises(tmp_path):
    broken = tmp_path / 'jukebox.yaml'
    broken.write_text('a: [b\n')
    with pytest.raises(cm.MigrationError):
        cm.migrate_settings(str(broken))


def test_describe(settings):
    _, jukebox_file, logger_file = settings
    lines = cm.describe(cm.migrate_settings(jukebox_file, logger_file))
    assert lines[0] == f"Migrated '{jukebox_file}' from version 1 to {cm.CURRENT_VERSION}"
    assert "  - Changed 'modules.named.player' from 'playermpd' to 'player.plugin'" in lines
    assert any(line.startswith('  Previous version saved as') for line in lines)


def test_cli(settings, capsys):
    import run_migrate_config
    _, jukebox_file, logger_file = settings
    assert run_migrate_config.main(['-c', jukebox_file, '-l', logger_file, '--dry-run']) == 0
    assert 'Dry run, nothing was changed' in capsys.readouterr().out
    assert run_migrate_config.main(['-c', jukebox_file, '-l', logger_file]) == 0
    assert run_migrate_config.main(['-c', jukebox_file, '-l', logger_file]) == 0
    assert 'Configuration is up to date' in capsys.readouterr().out
    assert run_migrate_config.main(['-c', jukebox_file + '.missing']) == 1
