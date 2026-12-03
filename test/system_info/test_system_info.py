import logging
import logging.handlers

import pytest

import jukebox.system_info as system_info
import misc.loggingext as loggingext


def test_os_name_and_model(tmp_path):
    os_release = tmp_path / 'os-release'
    os_release.write_text('NAME="Debian GNU/Linux"\nPRETTY_NAME="Debian GNU/Linux 13 (trixie)"\nID=debian\n')
    model = tmp_path / 'model'
    model.write_bytes(b'Raspberry Pi Zero 2 W Rev 1.0\x00')

    assert system_info.read_os_name(str(os_release)) == 'Debian GNU/Linux 13 (trixie)'
    assert system_info.read_model(str(model)) == 'Raspberry Pi Zero 2 W Rev 1.0'


def test_missing_files_give_none(tmp_path):
    missing = str(tmp_path / 'missing')
    assert system_info.read_os_name(missing) is None
    assert system_info.read_model(missing) is None
    assert system_info.read_uptime(missing) is None
    assert system_info.read_memory(missing) is None
    assert system_info.read_load(missing) is None


def test_uptime_memory_and_load(tmp_path):
    (tmp_path / 'uptime').write_text('12345.67 40000.00\n')
    (tmp_path / 'meminfo').write_text('MemTotal:         427736 kB\nMemFree:  1000 kB\nMemAvailable:     200000 kB\n')
    (tmp_path / 'loadavg').write_text('0.52 0.40 0.31 1/123 4567\n')

    assert system_info.read_uptime(str(tmp_path / 'uptime')) == 12345
    assert system_info.read_memory(str(tmp_path / 'meminfo')) == {'total': 427736 * 1024, 'available': 200000 * 1024}
    assert system_info.read_load(str(tmp_path / 'loadavg')) == [0.52, 0.40, 0.31]


def test_collect_works_on_any_system():
    info = system_info.collect()
    assert info['hostname']
    assert info['python']


def test_tail_lines_of_small_file(tmp_path):
    log = tmp_path / 'app.log'
    log.write_text(''.join(f'line {i}\n' for i in range(10)))

    assert system_info.tail_lines(str(log), 3) == {'lines': ['line 7', 'line 8', 'line 9'], 'truncated': True}
    assert system_info.tail_lines(str(log), 50) == {'lines': [f'line {i}' for i in range(10)], 'truncated': False}


def test_tail_lines_reads_only_the_end_and_drops_the_cut_line(tmp_path):
    log = tmp_path / 'app.log'
    log.write_text(''.join(f'line {i:04}\n' for i in range(1000)))

    tail = system_info.tail_lines(str(log), 500, max_bytes=105)
    # 105 bytes = 10 full lines of 10 bytes and the end of one more line
    assert tail['lines'] == [f'line {i:04}' for i in range(990, 1000)]
    assert tail['truncated'] is True


def test_tail_lines_survives_broken_utf8(tmp_path):
    log = tmp_path / 'app.log'
    log.write_bytes(b'ok\n\xff\xfe broken\n')
    assert system_info.tail_lines(str(log), 5)['lines'][0] == 'ok'


@pytest.fixture
def jb_file_handlers(tmp_path):
    jb = logging.getLogger('jb')
    debug = logging.handlers.RotatingFileHandler(tmp_path / 'app.log')
    debug.name = 'debug_file_handler'
    debug.setLevel(logging.DEBUG)
    error = logging.handlers.RotatingFileHandler(tmp_path / 'errors.log')
    error.name = 'error_file_handler'
    error.setLevel(logging.ERROR)
    jb.addHandler(debug)
    jb.addHandler(error)
    # Same handler on the root logger: must be found once
    logging.getLogger().addHandler(debug)
    yield debug, error
    for h in (debug, error):
        jb.removeHandler(h)
        logging.getLogger().removeHandler(h)
        h.close()


def test_debug_logging_switches_only_the_app_log(jb_file_handlers):
    debug, error = jb_file_handlers
    assert loggingext.file_handlers('debug_file_handler') == [debug]
    assert loggingext.is_debug_logging() is True

    assert loggingext.set_debug_logging(False) is True
    assert debug.level == logging.INFO
    assert error.level == logging.ERROR
    assert loggingext.is_debug_logging() is False

    loggingext.set_debug_logging(True)
    assert debug.level == logging.DEBUG


def test_debug_logging_without_file_handler():
    assert loggingext.file_handlers('debug_file_handler') == []
    assert loggingext.set_debug_logging(True) is False
    assert loggingext.is_debug_logging() is False
