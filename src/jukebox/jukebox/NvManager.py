"""
Non-volatile dictionaries that are stored as JSON files

The files are written atomically (temporary file, fsync, rename), so a power loss while saving leaves
either the previous or the new content on disk, never a truncated file. A file that cannot be read
at start-up is moved aside and the dictionary starts empty instead of breaking the caller.
"""
import hashlib
import json
import logging
import os
import tempfile

logger = logging.getLogger('jb.nvmanager')


class nv_manager():
    def __init__(self):
        self.all_nv_objects = []

    def load(self, default_filename, type=None):
        new_nv_dict = nv_dict(default_filename)
        self.all_nv_objects.append(new_nv_dict)
        return new_nv_dict

    def save_all(self):
        for nv_obj in self.all_nv_objects:
            nv_obj.save_to_json()


class nv_dict(dict):
    """A dict that can be saved to and loaded from a JSON file. It is only written when its content changed."""

    def __init__(self, default_filename=None):
        super().__init__()

        self.initial_hash = None
        self.default_filename = default_filename
        self.default_filename_is_writeable = False

        if self.default_filename is not None:
            if os.path.isfile(self.default_filename) and os.access(self.default_filename, os.R_OK):
                self._load_or_reset(self.default_filename)
                self.default_filename_is_writeable = os.access(self.default_filename, os.W_OK)
            else:
                logger.info(f"File '{self.default_filename}' does not exist, creating it")
                self.default_filename_is_writeable = True
                _write_json_atomic(self.default_filename, self)
        self.initial_hash = self.hash()

    def _load_or_reset(self, path):
        try:
            self.init_from_json(path)
        except (ValueError, OSError) as e:
            backup = f"{path}.corrupt"
            logger.error(f"Cannot read '{path}' ({e.__class__.__name__}: {e}). "
                         f"Starting with empty status, the old file is kept as '{backup}'")
            self.clear()
            try:
                os.replace(path, backup)
            except OSError as move_error:
                logger.error(f"Cannot move '{path}' aside: {move_error}")

    def init_from_json(self, path=None, merge=False):
        with open(path) as f:
            content = json.load(f)
        if not isinstance(content, dict):
            raise ValueError(f"Expected a JSON object, got {type(content).__name__}")
        if merge is False:
            self.clear()
        self.update(content)

    def hash(self):
        return hashlib.md5(json.dumps(self, sort_keys=True).encode('UTF8')).digest()

    def save_to_json(self, filename=None):
        """Write the content to ``filename`` (default: the file it was loaded from) if it has changed"""
        actual_hash = self.hash()
        if self.initial_hash == actual_hash:
            return

        save_to_filename = None
        if filename is not None:
            if os.access(filename, os.W_OK):
                save_to_filename = filename
        elif self.default_filename_is_writeable:
            save_to_filename = self.default_filename

        if save_to_filename is None:
            return
        try:
            _write_json_atomic(save_to_filename, self)
        except OSError as e:
            logger.error(f"Cannot save '{save_to_filename}': {e}")
            return
        self.initial_hash = actual_hash
        logger.debug(f"Saved '{save_to_filename}'")


def _write_json_atomic(filename, content):
    directory = os.path.dirname(os.path.abspath(filename))
    fd, temporary = tempfile.mkstemp(prefix='.tmp-', suffix='.json', dir=directory)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(content, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(filename):
            os.chmod(temporary, os.stat(filename).st_mode & 0o777)
        else:
            os.chmod(temporary, 0o644)
        os.replace(temporary, filename)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
