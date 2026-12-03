import subprocess
from unittest import mock

import pytest

import jukebox.wifi_nm as wifi_nm

NMCLI = '/usr/bin/nmcli'

DEVICES = 'wlan0:wifi:connected:preconfigured\nlo:loopback:connected (externally):lo\n'
CONNECTIONS = (
    'preconfigured:11111111-1111-1111-1111-111111111111:802-11-wireless:yes\n'
    'Phoniebox_Hotspot:22222222-2222-2222-2222-222222222222:802-11-wireless:no\n'
    'Oma\\:WLAN:33333333-3333-3333-3333-333333333333:802-11-wireless:no\n'
    'lo:44444444-4444-4444-4444-444444444444:loopback:yes\n'
)
DETAILS = {
    '11111111-1111-1111-1111-111111111111': (
        '802-11-wireless.ssid:Zuhause\n802-11-wireless.mode:infrastructure\n'
        '802-11-wireless.hidden:no\nconnection.autoconnect-priority:0\n'),
    '22222222-2222-2222-2222-222222222222': (
        '802-11-wireless.ssid:Phoniebox_Hotspot\n802-11-wireless.mode:ap\n'
        '802-11-wireless.hidden:no\nconnection.autoconnect-priority:0\n'),
    '33333333-3333-3333-3333-333333333333': (
        '802-11-wireless.ssid:Oma\\:WLAN\n802-11-wireless.mode:infrastructure\n'
        '802-11-wireless.hidden:yes\nconnection.autoconnect-priority:5\n'),
}
SCAN = (
    '*:Zuhause:72:WPA2\n'
    ' :Zuhause:40:WPA2\n'
    ' :Nachbar:80:WPA1 WPA2\n'
    ' ::60:WPA2\n'
    ' :Cafe:30:\n'
)


class FakeNmcli:
    def __init__(self, fail=None):
        self.calls = []
        self.fail = fail or {}

    def __call__(self, args):
        self.calls.append(list(args))
        nm_args = args[args.index(NMCLI) + 1:]
        out = ''
        if nm_args[-1] == 'device':
            out = DEVICES
        elif nm_args[-2:] == ['connection', 'show']:
            out = CONNECTIONS
        elif 'show' in nm_args and nm_args[-2] == 'uuid':
            out = DETAILS[nm_args[-1]]
        elif 'list' in nm_args:
            out = SCAN
        for word, message in self.fail.items():
            if word in nm_args:
                return subprocess.CompletedProcess(args, 4, b'', message.encode())
        return subprocess.CompletedProcess(args, 0, out.encode(), b'')

    def changes(self):
        return [call for call in self.calls if call[:2] == ['sudo', '-n']]


@pytest.fixture
def nm():
    fake = FakeNmcli()
    return wifi_nm.NetworkManagerWifi(run=fake, nmcli=NMCLI), fake


def test_split_terse_handles_escapes():
    assert wifi_nm.split_terse('a\\:b:c\\\\d:') == ['a:b', 'c\\d', '']


def test_not_available_without_nmcli():
    wifi = wifi_nm.NetworkManagerWifi(run=FakeNmcli(), nmcli='')
    assert wifi.available is False
    with pytest.raises(wifi_nm.WifiError):
        wifi.saved_networks()


def test_device(nm):
    wifi, _ = nm
    assert wifi.device() == {'device': 'wlan0', 'state': 'connected', 'connection': 'preconfigured'}


def test_saved_networks_skip_the_hotspot_and_use_the_ssid(nm):
    wifi, fake = nm
    networks = wifi.saved_networks()

    assert networks == [
        {'uuid': '11111111-1111-1111-1111-111111111111', 'name': 'preconfigured', 'ssid': 'Zuhause',
         'active': True, 'hidden': False, 'priority': 0},
        {'uuid': '33333333-3333-3333-3333-333333333333', 'name': 'Oma:WLAN', 'ssid': 'Oma:WLAN',
         'active': False, 'hidden': True, 'priority': 5},
    ]
    # Reading needs no sudo
    assert fake.changes() == []
    assert all(call[0] == NMCLI for call in fake.calls)


def test_scan_keeps_strongest_entry_per_name(nm):
    wifi, _ = nm
    assert wifi.scan() == [
        {'ssid': 'Nachbar', 'signal': 80, 'secure': True, 'in_use': False},
        {'ssid': 'Zuhause', 'signal': 72, 'secure': True, 'in_use': True},
        {'ssid': 'Cafe', 'signal': 30, 'secure': False, 'in_use': False},
    ]


def test_add_saves_without_connecting(nm):
    wifi, fake = nm
    result = wifi.add('Ferienhaus', 'geheim123')

    assert result['ssid'] == 'Ferienhaus'
    [call] = fake.changes()
    assert call[:5] == ['sudo', '-n', NMCLI, 'connection', 'add']
    assert call[call.index('ssid') + 1] == 'Ferienhaus'
    assert call[call.index('wifi-sec.psk') + 1] == 'geheim123'
    assert call[call.index('connection.uuid') + 1] == result['uuid']
    assert call[call.index('ifname') + 1] == 'wlan0'
    assert call[call.index('802-11-wireless.hidden') + 1] == 'no'
    assert 'up' not in call


def test_add_open_hidden_network(nm):
    wifi, fake = nm
    wifi.add('Versteckt', '', hidden=True)

    [call] = fake.changes()
    assert 'wifi-sec.psk' not in call
    assert call[call.index('802-11-wireless.hidden') + 1] == 'yes'


def test_add_replaces_a_saved_network_with_the_same_name(nm):
    wifi, fake = nm
    wifi.add('Oma:WLAN', 'neuespasswort')

    add, delete = fake.changes()
    assert add[3:5] == ['connection', 'add']
    assert delete[3:] == ['connection', 'delete', 'uuid', '33333333-3333-3333-3333-333333333333']


def test_add_does_not_replace_the_network_in_use(nm):
    wifi, fake = nm
    wifi.add('Zuhause', 'neuespasswort')
    assert len(fake.changes()) == 1


@pytest.mark.parametrize('ssid, password', [
    ('', 'geheim123'),
    ('x' * 33, 'geheim123'),
    ('a\nb', 'geheim123'),
    ('Netz', 'kurz'),
    ('Netz', 'x' * 64),
    ('Netz', 'umlaut-ä-passwort'),
])
def test_add_rejects_invalid_input(nm, ssid, password):
    wifi, fake = nm
    with pytest.raises(wifi_nm.WifiError):
        wifi.add(ssid, password)
    assert fake.changes() == []


def test_hex_psk_is_accepted():
    assert wifi_nm.validate_password('a' * 64) == 'a' * 64


def test_delete(nm):
    wifi, fake = nm
    wifi.delete('33333333-3333-3333-3333-333333333333')
    assert fake.changes() == [['sudo', '-n', NMCLI, 'connection', 'delete', 'uuid',
                               '33333333-3333-3333-3333-333333333333']]


def test_network_in_use_and_hotspot_cannot_be_deleted(nm):
    wifi, fake = nm
    with pytest.raises(wifi_nm.WifiError, match='connected'):
        wifi.delete('11111111-1111-1111-1111-111111111111')
    with pytest.raises(wifi_nm.WifiError, match='Unknown'):
        wifi.delete('22222222-2222-2222-2222-222222222222')
    assert fake.changes() == []


def test_nmcli_errors_are_raised_without_logging_the_password(caplog):
    fake = FakeNmcli(fail={'add': 'Error: 802-11-wireless-security.psk: property is invalid.'})
    wifi = wifi_nm.NetworkManagerWifi(run=fake, nmcli=NMCLI)

    with pytest.raises(wifi_nm.WifiError, match='property is invalid'):
        wifi.add('Netz', 'geheim123')
    assert 'geheim123' not in caplog.text


def test_connect_runs_in_background(nm):
    wifi, _ = nm
    with mock.patch.object(wifi_nm.subprocess, 'Popen') as popen:
        wifi.connect('33333333-3333-3333-3333-333333333333')

    args = popen.call_args.args[0]
    assert args[-2:] == [NMCLI, '33333333-3333-3333-3333-333333333333']
    assert 'sleep 2' in args[2]
    with pytest.raises(wifi_nm.WifiError):
        wifi.connect('22222222-2222-2222-2222-222222222222')
