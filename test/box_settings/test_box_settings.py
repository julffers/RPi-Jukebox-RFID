import os

import pytest
from ruamel.yaml import YAML

import jukebox.box_settings as box_settings
import jukebox.cfghandler as cfghandler


@pytest.fixture
def cfg(tmp_path):
    path = tmp_path / 'jukebox.yaml'
    path.write_text(
        "# Comment that must survive\n"
        "pulse:\n"
        "  startup_volume: 40  # volume after start\n"
        "jingle:\n"
        "  volume: 30\n"
        "speaking_text:\n"
        "  lang: de\n"
        "playermpd:\n"
        "  end_of_playlist_next_action: bogus\n"
    )
    handler = cfghandler.ConfigHandler('test-box-settings')
    cfghandler.load_yaml(handler, str(path))
    box_settings._restart_required.clear()
    yield handler
    box_settings._restart_required.clear()


def _saved(cfg):
    with open(cfg.loaded_from) as stream:
        return YAML().load(stream)


def test_get_settings_reports_values_and_defaults(cfg):
    settings = box_settings.get_settings(cfg)

    assert settings['values']['pulse.startup_volume'] == 40
    assert settings['values']['jingle.volume'] == 30
    assert settings['values']['speaking_text.lang'] == 'de'
    # Missing values show the default the Jukebox uses
    assert settings['values']['jingle.play_startup_sound'] is True
    assert settings['values']['host.wlan_power.disable_power_down'] is True
    # Invalid values show the default the Jukebox falls back to
    assert settings['values']['playermpd.end_of_playlist_next_action'] == 'none'
    assert 'pulse.toggle_on_connect' in settings['restart']
    assert 'jingle.volume' not in settings['restart']
    assert settings['restart_required'] == []
    assert 'de' in settings['choices']['speaking_text.lang']


def test_set_setting_saves_and_keeps_comments(cfg):
    result = box_settings.set_setting(cfg, 'jingle.volume', 25)

    assert result == {'key': 'jingle.volume', 'value': 25, 'restart_required': False}
    assert cfg.getn('jingle', 'volume') == 25
    assert _saved(cfg)['jingle']['volume'] == 25
    with open(cfg.loaded_from) as stream:
        text = stream.read()
    assert '# Comment that must survive' in text
    assert '# volume after start' in text


def test_nullable_setting_accepts_none(cfg):
    box_settings.set_setting(cfg, 'pulse.startup_volume', None)

    assert _saved(cfg)['pulse']['startup_volume'] is None
    assert box_settings.get_settings(cfg)['values']['pulse.startup_volume'] is None


def test_nested_setting_creates_missing_levels(cfg):
    box_settings.set_setting(cfg, 'host.wlan_power.disable_power_down', False)

    assert _saved(cfg)['host']['wlan_power']['disable_power_down'] is False


def test_restart_setting_is_remembered_only_when_changed(cfg):
    # Same as the default: nothing changes, no restart needed
    assert box_settings.set_setting(cfg, 'pulse.toggle_on_connect', True)['restart_required'] is False

    assert box_settings.set_setting(cfg, 'pulse.toggle_on_connect', False)['restart_required'] is True
    assert box_settings.get_settings(cfg)['restart_required'] == ['pulse.toggle_on_connect']
    # Still pending when set back, the running Jukebox has not read it
    assert box_settings.set_setting(cfg, 'pulse.toggle_on_connect', True)['restart_required'] is True


def test_choice_is_normalised(cfg):
    assert box_settings.set_setting(cfg, 'speaking_text.lang', 'EN-US')['value'] == 'en-us'


@pytest.mark.parametrize('key, value', [
    ('jingle.volume', 101),
    ('jingle.volume', -1),
    ('jingle.volume', 2.5),
    ('jingle.volume', '30'),
    ('jingle.volume', True),
    ('jingle.play_startup_sound', 1),
    ('jingle.play_startup_sound', None),
    ('speaking_text.lang', 'klingon'),
    ('playermpd.end_of_playlist_next_action', 'skip'),
])
def test_invalid_values_are_rejected(cfg, key, value):
    before = os.path.getmtime(cfg.loaded_from)
    with pytest.raises(box_settings.SettingError):
        box_settings.set_setting(cfg, key, value)
    assert os.path.getmtime(cfg.loaded_from) == before


def test_unknown_settings_cannot_be_changed(cfg):
    with pytest.raises(KeyError):
        box_settings.set_setting(cfg, 'rpc.bind_address', '0.0.0.0')
    with pytest.raises(KeyError):
        box_settings.set_setting(cfg, 'pulse', {})


def test_every_setting_default_is_valid():
    for setting in box_settings.SETTINGS.values():
        if setting.default is None:
            assert setting.nullable
        else:
            assert box_settings._validate(setting, setting.default) == setting.default
