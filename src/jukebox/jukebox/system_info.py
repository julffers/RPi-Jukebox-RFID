"""
System information and log excerpts for the Web App

All functions only read files and never fail: missing information is returned as None,
so the same code works on a Raspberry Pi, in a container and on a developer machine.
"""

import os
import platform
import socket
from typing import List, Optional

#: Most bytes read from the end of a log file, keeps the RPC answer small on a Pi Zero
LOG_TAIL_MAX_BYTES = 256 * 1024


def _read_text(path: str) -> Optional[str]:
    try:
        with open(path, 'rb') as stream:
            return stream.read().decode('utf-8', errors='replace')
    except OSError:
        return None


def read_os_name(path: str = '/etc/os-release') -> Optional[str]:
    """PRETTY_NAME from os-release, e.g. 'Debian GNU/Linux 13 (trixie)'"""
    text = _read_text(path)
    if text is None:
        return None
    for line in text.splitlines():
        key, _, value = line.partition('=')
        if key.strip() == 'PRETTY_NAME':
            return value.strip().strip('"\'') or None
    return None


def read_model(path: str = '/proc/device-tree/model') -> Optional[str]:
    """Hardware model, e.g. 'Raspberry Pi Zero 2 W Rev 1.0'"""
    text = _read_text(path)
    if text is None:
        return None
    return text.replace('\x00', '').strip() or None


def read_uptime(path: str = '/proc/uptime') -> Optional[int]:
    """Seconds since the system started"""
    text = _read_text(path)
    try:
        return int(float(text.split()[0]))
    except (AttributeError, IndexError, ValueError):
        return None


def read_memory(path: str = '/proc/meminfo') -> Optional[dict]:
    """Total and available memory in bytes"""
    text = _read_text(path)
    if text is None:
        return None
    values = {}
    for line in text.splitlines():
        key, _, rest = line.partition(':')
        parts = rest.split()
        if key in ('MemTotal', 'MemAvailable') and parts:
            try:
                values[key] = int(parts[0]) * 1024
            except ValueError:
                pass
    if 'MemTotal' not in values:
        return None
    return {'total': values['MemTotal'], 'available': values.get('MemAvailable')}


def read_load(path: str = '/proc/loadavg') -> Optional[List[float]]:
    """Load average over 1, 5 and 15 minutes"""
    text = _read_text(path)
    try:
        return [float(value) for value in text.split()[:3]]
    except (AttributeError, ValueError):
        return None


def collect() -> dict:
    """Information about the host system"""
    return {
        'hostname': socket.gethostname(),
        'model': read_model(),
        'os': read_os_name(),
        'kernel': platform.release(),
        'python': platform.python_version(),
        'uptime_sec': read_uptime(),
        'memory': read_memory(),
        'load': read_load(),
    }


def tail_lines(filename: str, lines: int, max_bytes: int = LOG_TAIL_MAX_BYTES) -> dict:
    """The last *lines* lines of a text file, reading at most *max_bytes* from its end

    :return: ``{'lines': [...], 'truncated': bool}``; *truncated* is true if the file has
        more lines than returned
    """
    lines = max(1, int(lines))
    size = os.path.getsize(filename)
    start = max(0, size - max_bytes)
    with open(filename, 'rb') as stream:
        stream.seek(start)
        data = stream.read()
    text = data.decode('utf-8', errors='replace')
    all_lines = text.splitlines()
    if start > 0 and all_lines:
        # The first line is cut off
        all_lines = all_lines[1:]
    result = all_lines[-lines:]
    return {'lines': result, 'truncated': start > 0 or len(all_lines) > len(result)}
