import json
import os
from unittest.mock import patch

import pytest

from jukebox.NvManager import nv_dict, nv_manager


def test_missing_file_is_created(tmp_path):
    status_file = tmp_path / 'status.json'

    status = nv_dict(str(status_file))

    assert status == {}
    assert json.loads(status_file.read_text()) == {}


def test_changes_are_saved_and_reloaded(tmp_path):
    status_file = tmp_path / 'status.json'
    manager = nv_manager()
    status = manager.load(str(status_file))
    status['player_status'] = {'last_played_folder': 'Stories'}

    manager.save_all()

    assert nv_dict(str(status_file)) == {'player_status': {'last_played_folder': 'Stories'}}


def test_unchanged_content_is_not_written(tmp_path):
    status_file = tmp_path / 'status.json'
    status = nv_dict(str(status_file))
    status['a'] = 1
    status.save_to_json()

    with patch('jukebox.NvManager._write_json_atomic') as write:
        status.save_to_json()

    write.assert_not_called()


@pytest.mark.parametrize('content', ['{"player_status": {', '', '[1, 2]'])
def test_unreadable_file_starts_empty_and_is_kept_aside(tmp_path, content):
    status_file = tmp_path / 'status.json'
    status_file.write_text(content)

    status = nv_dict(str(status_file))

    assert status == {}
    assert (tmp_path / 'status.json.corrupt').read_text() == content


def test_failed_write_keeps_previous_file(tmp_path):
    status_file = tmp_path / 'status.json'
    status = nv_dict(str(status_file))
    status['a'] = 1
    status.save_to_json()
    status['a'] = 2

    with patch('jukebox.NvManager.json.dump', side_effect=OSError('disk full')):
        status.save_to_json()

    assert json.loads(status_file.read_text()) == {'a': 1}
    assert [name for name in os.listdir(tmp_path) if name.startswith('.tmp-')] == []
