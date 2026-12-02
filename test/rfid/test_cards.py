import importlib
import sys
from unittest.mock import MagicMock, Mock

import pytest

import jukebox.plugs as plugin
import jukebox.publishing as publishing


def _passthrough_decorator(obj=None, **ignored_kwargs):
    if obj is None:
        return lambda decorated: decorated
    return obj


class FakeCardDatabase(dict):
    def __init__(self):
        super().__init__()
        self.saved = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def save(self):
        self.saved += 1


@pytest.fixture
def cards(monkeypatch):
    monkeypatch.setattr(plugin, 'register', _passthrough_decorator)
    monkeypatch.setattr(plugin, 'finalize', _passthrough_decorator)
    monkeypatch.setattr(plugin, 'atexit', _passthrough_decorator)
    monkeypatch.setattr(plugin, 'loaded_as', lambda ignored_name: 'cards')
    monkeypatch.setattr(publishing, 'get_publisher', MagicMock(return_value=MagicMock()))
    sys.modules.pop('components.rfid.cards', None)
    module = importlib.import_module('components.rfid.cards')
    database = FakeCardDatabase()
    monkeypatch.setattr(module, 'cfg_cards', database)
    yield module, database
    sys.modules.pop('components.rfid.cards', None)


def test_register_card_stores_args_and_kwargs_separately(cards):
    module, database = cards

    module.register_card('0009', 'change_volume', args=[15], kwargs={'step': 3}, overwrite=True)

    assert database['0009'] == {'alias': 'change_volume', 'args': [15], 'kwargs': {'step': 3}}
    assert database.saved == 1


def test_register_card_without_kwargs_stores_no_kwargs(cards):
    module, database = cards

    module.register_card('0010', 'play_folder', args=['Stories'])

    assert database['0010'] == {'alias': 'play_folder', 'args': ['Stories']}


def test_register_card_rejects_unknown_alias(cards):
    module, database = cards

    with pytest.raises(KeyError):
        module.register_card('0011', 'no_such_alias')
    assert '0011' not in database


def test_register_card_does_not_overwrite_by_default(cards):
    module, database = cards
    module.register_card('0012', 'play')

    with pytest.raises(KeyError):
        module.register_card('0012', 'pause')
    assert database['0012']['alias'] == 'play'


def test_play_random_card_only_considers_music_cards(cards, monkeypatch):
    cards_module, _ = cards
    entries = {
        '1': {'alias': 'shutdown'},
        '2': {'alias': 'play_card', 'args': ['Stories']},
        '3': {'alias': 'change_volume', 'args': [3]},
    }

    class Db(dict):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(cards_module, 'cfg_cards', Db(entries))
    call = Mock()
    monkeypatch.setattr(cards_module.plugs, 'call', call)
    monkeypatch.setattr(cards_module.random, 'choice', lambda items: items[0])

    assert cards_module.play_random_card() == '2'
    call.assert_called_once_with('player', 'ctrl', 'play_card', args=['Stories'], kwargs={})
