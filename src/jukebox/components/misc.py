"""
Miscellaneous function package
"""
import os
import time
import logging.handlers
import jukebox
import jukebox.plugs as plugin
import jukebox.utils
from jukebox.daemon import get_jukebox_daemon
import jukebox.cfghandler
import jukebox.box_settings as box_settings
import jukebox.system_info as system_info
import misc.loggingext

logger = logging.getLogger('jb.misc')
cfg = jukebox.cfghandler.get_handler('jukebox')


@plugin.register
def rpc_cmd_help():
    """Return all commands for RPC"""
    return plugin.summarize()


@plugin.register
def get_all_loaded_packages():
    """Get all successfully loaded plugins"""
    return plugin.get_all_loaded_packages()


@plugin.register
def get_all_failed_packages():
    """Get all plugins with error during load or initialization"""
    return plugin.get_all_failed_packages()


@plugin.register
def get_start_time():
    """Time when JukeBox has been started"""
    return time.ctime(get_jukebox_daemon().start_time)


def get_log(handler_name: str):
    """Get the log file from the loggers (debug_file_handler, error_file_handler)"""
    # With the correct logger.yaml, there is up to two RotatingFileHandler attached
    content = "No file handles configured"
    for h in logging.getLogger('jb').handlers:
        if isinstance(h, logging.handlers.RotatingFileHandler):
            content = f"No file handler with name {handler_name} configured"
            if h.name == handler_name:
                try:
                    size = os.path.getsize(h.baseFilename)
                    if size == 0:
                        content = f"Log file {h.baseFilename} is empty. (Could be good or bad: " \
                                  "Is the RotatingFileHandler configured as handler sink for jb in logger.yaml?)"
                        break
                    mtime = os.path.getmtime(h.baseFilename)
                    stime = get_jukebox_daemon().start_time
                    logger.debug(f"Accessing log file {h.baseFilename} modified time {time.ctime(mtime)} "
                                 f"(JB start time {time.ctime(stime)})")
                    # Generous 3 second tolerance between file creation and jukebox start time recording
                    if mtime - stime < -3:
                        content = (f"Log file {h.baseFilename} too old for this Jukebox start! "
                                   f"Is the RotatingFileHandler configured as handler sink for jb in logger.yaml?")
                        break
                    with open(h.baseFilename) as stream:
                        content = stream.read()
                except Exception as e:
                    content = f"{e.__class__.__name__}: {e}"
                    logger.error(content)
                break
    return content


@plugin.register
def get_log_debug():
    """Get the log file (from the debug_file_handler)"""
    return get_log('debug_file_handler')


@plugin.register
def get_log_error():
    """Get the log file (from the error_file_handler)"""
    return get_log('error_file_handler')


#: Log files the Web App can show, by the name of their handler in logger.yaml
LOG_HANDLERS = {'app': 'debug_file_handler', 'errors': 'error_file_handler'}


@plugin.register
def get_log_tail(log: str = 'app', lines: int = 300):
    """The last lines of a log file: *log* is 'app' (app.log) or 'errors' (errors.log)

    Returns ``{'log', 'file', 'lines', 'truncated'}``. *file* is None if logger.yaml
    writes no such log file."""
    if log not in LOG_HANDLERS:
        raise KeyError(f"Unknown log '{log}', must be one of {', '.join(LOG_HANDLERS)}")
    lines = min(max(int(lines), 1), 2000)
    handlers = misc.loggingext.file_handlers(LOG_HANDLERS[log])
    if not handlers:
        return {'log': log, 'file': None, 'lines': [], 'truncated': False}
    filename = handlers[0].baseFilename
    handlers[0].flush()
    try:
        tail = system_info.tail_lines(filename, lines)
    except FileNotFoundError:
        tail = {'lines': [], 'truncated': False}
    return {'log': log, 'file': os.path.basename(filename), **tail}


@plugin.register
def get_debug_logging():
    """True if debug messages are written to app.log"""
    return misc.loggingext.is_debug_logging()


@plugin.register
def set_debug_logging(enabled: bool):
    """Write debug messages to app.log or not, stored as logging.debug in jukebox.yaml

    Debug messages help to find errors, but mean many writes to the SD card."""
    if not isinstance(enabled, bool):
        raise ValueError('enabled must be true or false')
    with cfg:
        cfg.setn('logging', 'debug', value=enabled)
        cfg.save(only_if_changed=True)
    if not misc.loggingext.set_debug_logging(enabled):
        logger.warning("No debug_file_handler in logger.yaml: app.log is not written")
    logger.info(f"Debug logging {'enabled' if enabled else 'disabled'}")
    return misc.loggingext.is_debug_logging()


@plugin.register
def get_system_info():
    """Information about the Jukebox and its host system"""
    info = system_info.collect()
    daemon = get_jukebox_daemon()
    info.update({
        'version': jukebox.version(),
        'git': daemon.git_state,
        'jukebox_start': daemon.start_time,
        'plugins_failed': plugin.get_all_failed_packages(),
        'debug_logging': misc.loggingext.is_debug_logging(),
    })
    return info


@plugin.register
def get_version():
    return jukebox.version()


@plugin.register
def get_git_state():
    """Return git state information for the current branch"""
    return get_jukebox_daemon().git_state


@plugin.register
def empty_rpc_call(msg: str = ''):
    """This function does nothing.

    The RPC command alias 'none' is mapped to this function.

    This is also used when configuration errors lead to non existing RPC command alias definitions.
    When the alias definition is void, we still want to return a valid function to simplify error handling
    up the module call stack.

    :param msg: If present, this message is send to the logger with severity warning
    """
    if msg:
        logger.warning(msg)


@plugin.register
def get_app_settings():
    """Return settings for web app stored in jukebox.yaml"""
    show_covers = cfg.setndefault('webapp', 'show_covers', value=True)

    return {
        'show_covers': show_covers
    }


@plugin.register
def get_box_settings():
    """Return the jukebox.yaml settings that can be changed in the Web App

    Includes which settings only take effect after a restart, and which of them were
    changed since the Jukebox started"""
    return box_settings.get_settings(cfg)


@plugin.register
def set_box_setting(key: str, value):
    """Change one jukebox.yaml setting, e.g. ``set_box_setting('jingle.volume', 30)``

    Only the settings returned by :func:`get_box_settings` can be changed. The value is checked
    and saved right away. Returns whether a restart is required for the change to take effect."""
    return box_settings.set_setting(cfg, key, value)


@plugin.register
def set_app_settings(settings={}):
    """Set configuration settings for the web app."""
    for key, value in settings.items():
        cfg.setn('webapp', key, value=value)
    # Save right away: otherwise the change is only stored on a clean shutdown
    cfg.save(only_if_changed=True)
