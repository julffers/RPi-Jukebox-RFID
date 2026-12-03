"""
WiFi networks through NetworkManager (nmcli), as used by Raspberry Pi OS Bookworm and Trixie

Saved networks can be listed, added and removed, and the box can switch to a saved network.
Adding a network does not connect to it: NetworkManager uses it when the current network is
gone, e.g. at the new place of the Phoniebox. This keeps the Web App reachable while setting up.

Changes run with ``sudo nmcli``: the Jukebox service has no NetworkManager permissions of its own
(no active login session). Reading works without sudo.

The access point profile of the auto hotspot is never listed or changed here.
"""

import logging
import shutil
import subprocess
import uuid as uuidlib
from typing import Callable, Dict, List, Optional, Sequence

logger = logging.getLogger('jb.host.wifi')

WIFI_TYPE = '802-11-wireless'
NMCLI_TIMEOUT_SEC = 30


class WifiError(RuntimeError):
    pass


def split_terse(line: str) -> List[str]:
    """Split a line of ``nmcli -t`` output: fields are separated by ':', and ':' and '\\' in values are escaped"""
    fields, current, escaped = [], [], False
    for char in line:
        if escaped:
            current.append(char)
            escaped = False
        elif char == '\\':
            escaped = True
        elif char == ':':
            fields.append(''.join(current))
            current = []
        else:
            current.append(char)
    fields.append(''.join(current))
    return fields


def _default_run(args: Sequence[str]) -> subprocess.CompletedProcess:
    return subprocess.run(list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                          check=False, timeout=NMCLI_TIMEOUT_SEC, env={'LC_ALL': 'C', 'PATH': '/usr/sbin:/usr/bin:/sbin:/bin'})


def validate_ssid(ssid) -> str:
    if not isinstance(ssid, str) or not ssid or len(ssid.encode('utf-8')) > 32:
        raise WifiError('The network name must have 1 to 32 bytes')
    if any(ord(char) < 32 for char in ssid):
        raise WifiError('The network name contains invalid characters')
    return ssid


def validate_password(password) -> Optional[str]:
    """WPA passphrase: 8 to 63 printable ASCII characters, or 64 hex digits. Empty for open networks"""
    if password is None or password == '':
        return None
    if not isinstance(password, str):
        raise WifiError('Invalid password')
    if len(password) == 64 and all(char in '0123456789abcdefABCDEF' for char in password):
        return password
    if not 8 <= len(password) <= 63 or any(not 32 <= ord(char) <= 126 for char in password):
        raise WifiError('The password must have 8 to 63 characters (letters, digits, punctuation)')
    return password


class NetworkManagerWifi:
    def __init__(self, run: Callable[[Sequence[str]], subprocess.CompletedProcess] = _default_run,
                 nmcli: Optional[str] = None):
        self._run = run
        self._nmcli = nmcli if nmcli is not None else shutil.which('nmcli')

    @property
    def available(self) -> bool:
        return bool(self._nmcli)

    def _call(self, *args, sudo=False) -> str:
        if not self.available:
            raise WifiError('NetworkManager (nmcli) is not available')
        cmd = (['sudo', '-n'] if sudo else []) + [self._nmcli] + list(args)
        ret = self._run(cmd)
        if ret.returncode != 0:
            message = (ret.stderr or b'').decode('utf-8', errors='replace').strip() or f'nmcli failed ({ret.returncode})'
            # Never log the arguments: they may contain the password
            logger.error(f"nmcli {args[0] if args else ''}: {message}")
            raise WifiError(message)
        return (ret.stdout or b'').decode('utf-8', errors='replace')

    def _lines(self, *args) -> List[List[str]]:
        return [split_terse(line) for line in self._call('-t', *args).splitlines() if line]

    def device(self) -> Optional[Dict]:
        """The first WiFi device: ``{'device', 'state', 'connection'}``"""
        for fields in self._lines('-f', 'DEVICE,TYPE,STATE,CONNECTION', 'device'):
            if len(fields) >= 4 and fields[1] == 'wifi':
                return {'device': fields[0], 'state': fields[2], 'connection': fields[3] or None}
        return None

    def _connection_details(self, uuid: str) -> Dict[str, str]:
        details = {}
        for line in self._call('-t', '-f', '802-11-wireless.ssid,802-11-wireless.mode,802-11-wireless.hidden,'
                               'connection.autoconnect-priority', 'connection', 'show', 'uuid', uuid).splitlines():
            key, _, value = line.partition(':')
            # Values may or may not be escaped in this output: rejoin unescaped ':' as well
            details[key.strip()] = ':'.join(split_terse(value))
        return details

    def saved_networks(self) -> List[Dict]:
        """Saved WiFi networks, without access point profiles (the auto hotspot)"""
        networks = []
        for fields in self._lines('-f', 'NAME,UUID,TYPE,ACTIVE', 'connection', 'show'):
            if len(fields) < 4 or fields[2] != WIFI_TYPE:
                continue
            name, uuid, _, active = fields[:4]
            details = self._connection_details(uuid)
            if details.get('802-11-wireless.mode', 'infrastructure') == 'ap':
                continue
            try:
                priority = int(details.get('connection.autoconnect-priority', '0'))
            except ValueError:
                priority = 0
            networks.append({
                'uuid': uuid,
                'name': name,
                'ssid': details.get('802-11-wireless.ssid') or name,
                'active': active == 'yes',
                'hidden': details.get('802-11-wireless.hidden') == 'yes',
                'priority': priority,
            })
        networks.sort(key=lambda n: (not n['active'], -n['priority'], n['ssid'].lower()))
        return networks

    def scan(self) -> List[Dict]:
        """Networks in range, strongest first, one entry per name"""
        found: Dict[str, Dict] = {}
        for fields in self._lines('-f', 'IN-USE,SSID,SIGNAL,SECURITY', 'device', 'wifi', 'list', '--rescan', 'auto'):
            if len(fields) < 4 or not fields[1]:
                # Hidden networks have no name
                continue
            try:
                signal = int(fields[2])
            except ValueError:
                signal = 0
            security = fields[3].strip()
            entry = {'ssid': fields[1], 'signal': signal, 'secure': security not in ('', '--'),
                     'in_use': fields[0].strip() == '*'}
            known = found.get(entry['ssid'])
            if known is None or signal > known['signal']:
                entry['in_use'] = entry['in_use'] or bool(known and known['in_use'])
                found[entry['ssid']] = entry
            elif entry['in_use']:
                known['in_use'] = True
        return sorted(found.values(), key=lambda n: (-n['signal'], n['ssid'].lower()))

    def _find(self, uuid: str) -> Dict:
        for network in self.saved_networks():
            if network['uuid'] == uuid:
                return network
        raise WifiError('Unknown network')

    def add(self, ssid: str, password: Optional[str] = None, hidden: bool = False) -> Dict:
        """Save a network without connecting to it. A saved network with the same name is replaced"""
        ssid = validate_ssid(ssid)
        password = validate_password(password)
        device = self.device()
        replaced = [n for n in self.saved_networks() if n['ssid'] == ssid and not n['active']]
        uuid = str(uuidlib.uuid4())
        args = ['connection', 'add', 'type', 'wifi', 'con-name', ssid, 'ssid', ssid, 'connection.uuid', uuid,
                'connection.autoconnect', 'yes', '802-11-wireless.hidden', 'yes' if hidden else 'no']
        if device:
            args += ['ifname', device['device']]
        if password:
            args += ['wifi-sec.key-mgmt', 'wpa-psk', 'wifi-sec.psk', password]
        self._call(*args, sudo=True)
        for old in replaced:
            self._call('connection', 'delete', 'uuid', old['uuid'], sudo=True)
        logger.info(f"Saved WiFi network '{ssid}'")
        return {'uuid': uuid, 'ssid': ssid}

    def delete(self, uuid: str) -> None:
        network = self._find(uuid)
        if network['active']:
            raise WifiError('The Phoniebox is connected through this network. Connect to another network first')
        self._call('connection', 'delete', 'uuid', uuid, sudo=True)
        logger.info(f"Removed WiFi network '{network['ssid']}'")

    def connect(self, uuid: str) -> None:
        """Switch to a saved network. Runs in the background: the current connection drops right away"""
        network = self._find(uuid)
        if not self.available:
            raise WifiError('NetworkManager (nmcli) is not available')
        # Give the RPC answer time to reach the Web App before the connection drops
        subprocess.Popen(['sh', '-c', 'sleep 2; exec sudo -n "$0" connection up uuid "$1"', self._nmcli, uuid],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                         start_new_session=True)
        logger.info(f"Switching to WiFi network '{network['ssid']}'")
