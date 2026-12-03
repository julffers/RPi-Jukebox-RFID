#!/usr/bin/env python
"""
Migrate jukebox.yaml and logger.yaml in shared/settings to the current version

The Jukebox does this automatically when it starts. Use this tool to see what changes
(``--dry-run``) or to migrate the files of another installation.

    $ ./run_migrate_config.py --dry-run
    $ ./run_migrate_config.py
"""
import argparse
import os
import sys

import jukebox.config_migration as config_migration


def main(argv=None) -> int:
    script_path = os.path.abspath(os.path.dirname(os.path.realpath(__file__)))
    settings_path = os.path.abspath(os.path.join(script_path, '../../shared/settings'))

    parser = argparse.ArgumentParser(description='Migrate the Jukebox configuration files to the current version')
    parser.add_argument('-c', '--conf', default=os.path.join(settings_path, 'jukebox.yaml'),
                        help='jukebox configuration file [default: %(default)s]', metavar='FILE')
    parser.add_argument('-l', '--logger', default=os.path.join(settings_path, 'logger.yaml'),
                        help='logger configuration file [default: %(default)s]', metavar='FILE')
    parser.add_argument('-n', '--dry-run', action='store_true', help='only show the changes')
    args = parser.parse_args(argv)

    if not os.path.isfile(args.conf):
        print(f"Configuration file '{args.conf}' not found", file=sys.stderr)
        return 1
    try:
        results = config_migration.migrate_settings(args.conf, args.logger, dry_run=args.dry_run)
    except config_migration.MigrationError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    lines = config_migration.describe(results)
    if not lines:
        print(f"Configuration is up to date (version {config_migration.CURRENT_VERSION})")
    else:
        if args.dry_run:
            print("Dry run, nothing was changed:")
        print('\n'.join(lines))
    return 0


if __name__ == '__main__':
    sys.exit(main())
