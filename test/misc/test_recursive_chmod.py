import os
import stat
from unittest.mock import patch

from misc import recursive_chmod


def _mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def test_recursive_chmod_sets_modes(tmp_path):
    (tmp_path / 'album').mkdir(mode=0o700)
    track = tmp_path / 'album' / '01.mp3'
    track.touch(mode=0o600)

    recursive_chmod(str(tmp_path), mode_files=0o666, mode_dirs=0o777)

    assert _mode(tmp_path / 'album') == 0o777
    assert _mode(track) == 0o666


def test_recursive_chmod_skips_entries_with_correct_mode(tmp_path):
    (tmp_path / 'album').mkdir()
    (tmp_path / 'album' / '01.mp3').touch()
    (tmp_path / 'album' / '02.mp3').touch()
    recursive_chmod(str(tmp_path), mode_files=0o666, mode_dirs=0o777)
    os.chmod(tmp_path / 'album' / '02.mp3', 0o600)

    with patch('misc.os.chmod', wraps=os.chmod) as chmod:
        recursive_chmod(str(tmp_path), mode_files=0o666, mode_dirs=0o777)

    chmod.assert_called_once_with(os.path.join(tmp_path, 'album', '02.mp3'), 0o666)
