"""
Access token for command line tools on the Phoniebox, needed when a password is set for the Web App

See :mod:`jukebox.api.access`.
"""
from typing import Dict
from urllib.parse import urlsplit

from jukebox.api.access import CLIENT_TOKEN_FILE

LOCAL_HOSTS = frozenset(('localhost', '127.0.0.1', '::1'))


def authorization_headers(url: str, token_file: str = CLIENT_TOKEN_FILE) -> Dict[str, str]:
    """Headers for a request to ``url``. The token is only sent to the Phoniebox itself"""
    if urlsplit(url).hostname not in LOCAL_HOSTS:
        return {}
    try:
        with open(token_file) as stream:
            token = stream.read().strip()
    except OSError:
        return {}
    return {'Authorization': f'Bearer {token}'} if token else {}
