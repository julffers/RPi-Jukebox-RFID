#!/usr/bin/env python
"""
Import cards and settings of a Version 2 installation (Phoniebox 2.x)

Imports folder cards, command cards, folder options with resume positions and the global settings
for volume, idle shutdown and second swipe. See [Import from Version 2](../../documentation/builders/import-v2.md).

Without ``--apply`` the tool only shows what it would import. Stop the Jukebox before applying:

    $ systemctl --user stop jukebox-daemon
    $ ./run_import_v2.py --v2 /mnt/old-sdcard/home/pi/RPi-Jukebox-RFID --apply
    $ systemctl --user start jukebox-daemon
"""
import argparse
import logging
import os
import sys

import jukebox.v2import as v2import

logger = logging.getLogger()
logger.setLevel(logging.INFO)
logconsole = logging.StreamHandler()
logconsole.setFormatter(logging.Formatter('%(levelname)-8s: %(message)s'))
logger.addHandler(logconsole)


def _default_library(jukebox_yaml):
    """Music library of Version 3, from the MPD configuration named in jukebox.yaml"""
    import jukebox.cfghandler as cfghandler
    from components.player import _get_music_library_path

    cfg = cfghandler.get_handler('jukebox')
    cfghandler.load_yaml(cfg, jukebox_yaml)
    mpd_conf = os.path.expanduser(cfg.getn('playermpd', 'mpd_conf', default='~/.config/mpd/mpd.conf'))
    return _get_music_library_path(mpd_conf)


def main():
    script_path = os.path.abspath(os.path.dirname(os.path.realpath(__file__)))
    settings_default = os.path.abspath(os.path.join(script_path, '../../shared/settings'))

    parser = argparse.ArgumentParser(
        description="Import cards and settings of a Version 2 Phoniebox. "
                    "Without --apply, only shows what would be imported.")
    parser.add_argument("--v2", required=True, metavar="DIR",
                        help="Version 2 installation directory (contains settings/ and shared/shortcuts/), "
                             "e.g. /home/pi/RPi-Jukebox-RFID")
    parser.add_argument("--v2-audiofolders", metavar="DIR", default=None,
                        help="Version 2 audio folders [default: <v2>/shared/audiofolders]")
    parser.add_argument("--library", metavar="DIR", default=None,
                        help="Version 3 music library [default: music_directory from the MPD configuration]")
    parser.add_argument("--settings", metavar="DIR", default=settings_default,
                        help=f"Version 3 settings directory [default: '{settings_default}']")
    parser.add_argument("--apply", action="store_true", default=False,
                        help="Write the changes. Backups of changed files are kept next to them")
    parser.add_argument("--overwrite", action="store_true", default=False,
                        help="Replace cards and folder settings that already exist in Version 3")
    parser.add_argument("--force", action="store_true", default=False,
                        help="Apply even if the Jukebox service is running (not recommended)")
    args = parser.parse_args()

    jukebox_yaml = os.path.join(args.settings, 'jukebox.yaml')
    files = v2import.V3Files(jukebox_yaml=jukebox_yaml,
                             cards_yaml=os.path.join(args.settings, 'cards.yaml'),
                             player_status=os.path.join(args.settings, 'music_player_status.json'))

    library = args.library
    if library is None:
        try:
            library = _default_library(jukebox_yaml)
        except Exception as e:
            logger.error(f"Cannot determine the music library ({e}), use --library")
            return 2
    library = os.path.expanduser(library or '')

    paths = v2import.V2Paths(root=os.path.expanduser(args.v2),
                             audiofolders=os.path.expanduser(args.v2_audiofolders) if args.v2_audiofolders else None)
    try:
        plan = v2import.plan_import(paths, library)
    except FileNotFoundError as e:
        logger.error(str(e))
        return 2

    print(v2import.format_plan(plan))

    if not args.apply:
        print("\nDry run, nothing was changed. Run again with --apply to import.")
        return 0

    if not args.force:
        import jukebox.plugs
        jukebox.plugs.ALLOW_DIRECT_IMPORTS = True
        import components.hostif.linux as host
        if host.is_any_jukebox_service_active():
            print("\nThe Jukebox service is running and would overwrite the import.")
            print("Stop it first and start it again afterwards:")
            print("$ systemctl --user stop jukebox-daemon")
            return 1

    result = v2import.apply_import(plan, files, overwrite=args.overwrite)
    print(f"\nImported {len(result['cards'])} cards, {len(result['folders'])} folder settings "
          f"and {len(result['settings'])} settings.")
    if result['kept']:
        print(f"Kept {len(result['kept'])} existing entries (use --overwrite to replace them):")
        for entry in result['kept']:
            print(f"  {entry}")
    for backup in result['backups']:
        print(f"Backup: {backup}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
