"""Tests for the RFID reader thread (ReaderRunner) and the USB keyboard reader decoding"""
import importlib
import sys
import threading
import time
import types
from unittest.mock import MagicMock

import pytest

import jukebox.cfghandler as cfghandler
import jukebox.plugs as plugs
import jukebox.publishing as publishing


def _passthrough(func):
    return func


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def time(self):
        return self.now

    @staticmethod
    def sleep(seconds):
        time.sleep(seconds)


class FastEvent(threading.Event):
    """Do not wait between cards in tests"""

    def wait(self, timeout=None):
        return self.is_set()


class FakeReader:
    """Yields the scripted card IDs, advancing the clock by the given seconds before each"""

    def __init__(self, script, clock):
        self.script = list(script)
        self.clock = clock
        self.stopped = False
        self.cleaned_up = False

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.cleaned_up = True

    def __iter__(self):
        return self

    def __next__(self):
        if self.stopped or not self.script:
            raise StopIteration
        advance, card_id = self.script.pop(0)
        self.clock.now += advance
        return card_id

    def stop(self):
        self.stopped = True


@pytest.fixture
def reader_module(monkeypatch):
    monkeypatch.setattr(plugs, 'finalize', _passthrough)
    monkeypatch.setattr(plugs, 'atexit', _passthrough)
    monkeypatch.setattr(plugs, 'loaded_as', lambda ignored_name: 'rfid')
    sys.modules.pop('components.rfid.reader', None)
    module = importlib.import_module('components.rfid.reader')
    yield module
    sys.modules.pop('components.rfid.reader', None)


@pytest.fixture
def env(reader_module, monkeypatch):
    """Card database, reader configuration, fake clock, publisher and plugs calls"""
    module = reader_module
    clock = FakeClock()
    monkeypatch.setattr(module, 'time', clock)

    cards = cfghandler.ConfigHandler('cards-test')
    cards.config_dict({
        '1111': {'alias': 'play_card', 'kwargs': {'folder': 'Hoerspiel', 'recursive': True}},
        '2222': {'alias': 'change_volume', 'args': [5]},
        '3333': {'alias': 'pause'},
    })
    monkeypatch.setattr(module, 'cfg_cards', cards)

    rfid = cfghandler.ConfigHandler('rfid-test')
    rfid.config_dict({'rfid': {'readers': {'usb': {'module': 'fake', 'same_id_delay': 1.0}}}})
    monkeypatch.setattr(module, 'cfg_rfid', rfid)

    publisher = MagicMock()
    monkeypatch.setattr(publishing, 'get_publisher', MagicMock(return_value=publisher))
    calls = MagicMock()
    monkeypatch.setattr(plugs, 'call_ignore_errors', calls)
    detected = []
    monkeypatch.setattr(module.rfid_card_detect_callbacks, 'run_callbacks',
                        lambda card_id, state: detected.append((card_id, state)))

    env = types.SimpleNamespace(module=module, clock=clock, rfid=rfid, publisher=publisher,
                                calls=calls, detected=detected, reader=None)

    def run(script, **reader_cfg):
        rfid['rfid']['readers']['usb'].update(reader_cfg)

        def make_reader(ignored_key):
            env.reader = FakeReader(script, clock)
            return env.reader

        monkeypatch.setattr(module, 'importlib',
                            types.SimpleNamespace(import_module=lambda *a: types.SimpleNamespace(ReaderClass=make_reader)))
        runner = module.ReaderRunner('usb')
        runner._cancel = FastEvent()
        runner.run()
        return runner

    env.run = run
    return env


def called(env):
    return [(c.args, c.kwargs) for c in env.calls.call_args_list]


def test_registered_card_runs_its_command(env):
    env.run([(0, '1111')])
    assert called(env) == [(('player', 'ctrl', 'play_card'),
                            {'args': None, 'kwargs': {'folder': 'Hoerspiel', 'recursive': True}})]
    env.publisher.send.assert_called_once_with('rfid.card_id', '1111')
    states = [state for _, state in env.detected]
    assert states == [env.module.RfidCardDetectState.received, env.module.RfidCardDetectState.isRegistered]
    assert env.reader.cleaned_up


def test_unknown_card_is_published_only(env):
    env.run([(0, '9999')])
    env.calls.assert_not_called()
    env.publisher.send.assert_called_once_with('rfid.card_id', '9999')
    assert env.detected[-1] == ('9999', env.module.RfidCardDetectState.isUnkown)


def test_empty_reads_are_ignored(env):
    env.run([(0, ''), (0, ''), (0, '3333'), (0, '')])
    assert len(env.calls.call_args_list) == 1


def test_same_card_within_delay_is_ignored(env):
    # A card that lies on the reader is read again and again: it must play once
    env.run([(0, '1111'), (0.3, '1111'), (0.3, '1111')])
    assert len(env.calls.call_args_list) == 1


def test_same_card_after_delay_triggers_again(env):
    # Second swipe: the same card placed again after a pause
    env.run([(0, '1111'), (1.5, '1111')])
    assert len(env.calls.call_args_list) == 2


def test_delay_counts_from_the_last_read(env):
    # The delay restarts with every read, so a card lying on the reader never re-triggers
    env.run([(0, '1111'), (0.8, '1111'), (0.8, '1111'), (0.8, '1111')])
    assert len(env.calls.call_args_list) == 1


def test_configured_same_id_delay(env):
    env.run([(0, '1111'), (1.5, '1111'), (3.5, '1111')], same_id_delay=3)
    assert len(env.calls.call_args_list) == 2


def test_other_card_triggers_immediately(env):
    env.run([(0, '1111'), (0.1, '3333'), (0.1, '1111')])
    assert [args[2] for args, _ in called(env)] == ['play_card', 'pause', 'play_card']


def test_ignore_same_id_delay_card_repeats(env):
    # Volume cards repeat as long as they lie on the reader
    env.run([(0, '2222'), (0.2, '2222'), (0.2, '2222')])
    assert called(env) == [(('volume', 'ctrl', 'change_volume'), {'args': [5], 'kwargs': None})] * 3


def test_stop_ends_the_loop(env, monkeypatch):
    module = env.module
    runner = None

    class StoppingReader(FakeReader):
        def __next__(self):
            card_id = super().__next__()
            runner.stop()
            return card_id

    def make_reader(ignored_key):
        env.reader = StoppingReader([(0, '1111'), (5, '3333')], env.clock)
        return env.reader

    monkeypatch.setattr(module, 'importlib',
                        types.SimpleNamespace(import_module=lambda *a: types.SimpleNamespace(ReaderClass=make_reader)))
    runner = module.ReaderRunner('usb')
    runner._cancel = FastEvent()
    runner.run()
    env.calls.assert_not_called()
    assert env.reader.stopped and env.reader.cleaned_up


def test_reader_without_removal_action_starts(env):
    # A hand written rfid.yaml without card_removal_action used to crash the reader thread
    env.run([(0, '3333')])
    assert len(env.calls.call_args_list) == 1


def test_place_not_swipe_without_removal_action_is_disabled(env, monkeypatch):
    env.rfid['rfid']['readers']['usb']['place_not_swipe'] = {'enabled': True}
    monkeypatch.setattr(env.module, 'importlib',
                        types.SimpleNamespace(import_module=lambda *a: types.SimpleNamespace(ReaderClass=None)))
    runner = env.module.ReaderRunner('usb')
    assert runner._cfg_place_not_swipe is False
    assert runner._timer_thread is None


def test_card_removal_timer_runs_action_once_after_removal(reader_module):
    action = threading.Event()
    count = []
    watchdog = reader_module.CardRemovalTimerClass(lambda: (count.append(1), action.set()))
    watchdog.daemon = True
    watchdog.start()
    # Card lies on the reader
    watchdog.trigger.set()
    time.sleep(0.5)
    assert not action.is_set()
    # Card removed
    watchdog.trigger.clear()
    assert action.wait(3)
    time.sleep(1.5)
    assert count == [1]


# ---------------------------------------------------------------------------
# USB keyboard reader (e.g. EM4100 readers): key codes to card ID
# ---------------------------------------------------------------------------


@pytest.fixture
def usb_reader(monkeypatch):
    monkeypatch.setattr(plugs, 'ALLOW_DIRECT_IMPORTS', True)
    # Other tests replace evdev with a mock, the key decoding needs the real one
    usb_name = 'components.rfid.hardware.generic_usb.generic_usb'
    for name in list(sys.modules):
        if name in ('evdev', usb_name) or name.startswith('evdev.'):
            monkeypatch.delitem(sys.modules, name)
    evdev = pytest.importorskip('evdev')
    usb = importlib.import_module(usb_name)
    reader = object.__new__(usb.ReaderClass)
    reader._logger = MagicMock()
    reader.keys = "X^1234567890XXXXqwertzuiopXXXXasdfghjklXXXXXyxcvbnmXXXXXXXXXXXXXXXXXXXXXXX"
    reader.log_all_keys = False
    reader._keep_running = True
    reader.dev = MagicMock()
    return reader, evdev, usb


def reads(reader, *batches):
    """dev.read() results: the given event batches, then nothing and the reader stops (no endless loop)"""
    pending = list(batches)

    def read():
        if pending:
            batch = pending.pop(0)
            if isinstance(batch, Exception):
                raise batch
            return batch
        reader.stop()
        raise BlockingIOError()

    return read


def key_events(evdev, text):
    codes = {str(d): getattr(evdev.ecodes, f'KEY_{d}') for d in range(10)}
    events = []
    for char in text:
        code = codes[char]
        events.append(evdev.InputEvent(0, 0, evdev.ecodes.EV_KEY, code, 1))
        events.append(evdev.InputEvent(0, 0, evdev.ecodes.EV_KEY, code, 0))
    events.append(evdev.InputEvent(0, 0, evdev.ecodes.EV_KEY, evdev.ecodes.KEY_ENTER, 1))
    return events


def test_usb_reader_decodes_digits(usb_reader, monkeypatch):
    reader, evdev, usb = usb_reader
    monkeypatch.setattr(usb, 'select', types.SimpleNamespace(select=lambda *a: ([reader.dev], [], [])))
    reader.dev.read.side_effect = reads(reader, key_events(evdev, '0012345678'))
    assert reader.read_card() == '0012345678'


def test_usb_reader_waits_for_enter(usb_reader, monkeypatch):
    reader, evdev, usb = usb_reader
    monkeypatch.setattr(usb, 'select', types.SimpleNamespace(select=lambda *a: ([reader.dev], [], [])))
    events = key_events(evdev, '0098765432')
    reader.dev.read.side_effect = reads(reader, events[:7], BlockingIOError(), events[7:])
    assert reader.read_card() == '0098765432'


def test_usb_reader_stops(usb_reader, monkeypatch):
    reader, evdev, usb = usb_reader
    monkeypatch.setattr(usb, 'select', types.SimpleNamespace(select=lambda *a: ([], [], [])))

    reader.dev.read.side_effect = reads(reader)
    with pytest.raises(StopIteration):
        reader.read_card()
