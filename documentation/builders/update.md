# Update

- [Update Version 3](#update-version-3)
  - [With the update script](#with-the-update-script)
  - [With the installer](#with-the-installer)
  - [What is kept](#what-is-kept)
  - [Configuration migration](#configuration-migration)
  - [Undo an update](#undo-an-update)
  - [Developers: update with git](#developers-update-with-git)
- [Switch from Version 2](#switch-from-version-2)

## Update Version 3

An update installs the software of the new version and keeps your settings, cards, audio files
and playlists (the `shared` folder). Settings of an older version are migrated automatically.

> [!TIP]
> Before an update, copy the folder `~/RPi-Jukebox-RFID/shared/settings` to your computer
> (e.g. with `scp` or Samba). It is small and contains everything you configured.

### With the update script

Installations from Version 3.7 on save their installation options in
`shared/settings/install_options.env`. The update script runs the installer of the newest
version of the same branch again, with these options and without questions:

```bash
bash ~/RPi-Jukebox-RFID/installation/update-jukebox.sh
```

It takes about as long as an installation (on a Pi Zero 2 W up to 30 minutes). Start it in
`tmux` or `screen` if your SSH connection may drop. Reboot afterwards.

Options:

| Option | Description |
| --- | --- |
| `--branch <branch>` | Update from another branch, e.g. `future3/develop` |
| `--user <github user>` | Update from another fork |
| `--yes` | Do not ask for confirmation |
| `--reboot` | Reboot after a successful update |

The RFID reader configuration (`shared/settings/rfid.yaml`) is kept. To configure another
reader, use the [reader configuration tool](../developers/rfid/basics.md#reader-configuration) after the update.

### With the installer

For installations without saved options (Version 3.6 and earlier, or 3.7 pre-releases), run
the [installer](installation.md#install-phoniebox-software) again. When it finds the existing
installation, it asks what to do:

1. **Update** (default): install the new software and keep the `shared` folder
2. **Fresh install**: move the existing installation to a backup folder and start with the
   default settings
3. **Abort**

The installer then asks the usual questions. If a reader is configured already, it asks
whether to replace that configuration (default: no).

For the [non-interactive installation](installation.md#non-interactive-installation), choose with
`EXISTING_INSTALL_ACTION`: `keep` (default), `backup` or `remove`.

### What is kept

| Kept | Reinstalled |
| --- | --- |
| `shared/settings`: configuration, cards, RFID reader, Spotify login, Web App password | Software, Web App, system services |
| `shared/audiofolders`, `shared/playlists` | MPD configuration (unless you chose not to overwrite it) |
| `shared/logs` | Packages and Python modules of the new version |
| The Python environment (`.venv`), updated with the new requirements | |

The previous software is moved to `~/RPi-Jukebox-RFID.bak-<date>`. Local changes to files of
the software (not in `shared`) stay there. Delete the folder when everything works.

### Configuration migration

New versions may rename, move or remove settings. The Jukebox migrates
`shared/settings/jukebox.yaml` and `shared/settings/logger.yaml` when it starts, and the installer
does the same during an update. Your values are kept, also the ones that differ from the
defaults. New settings are added with their default value.

Before a file is changed, the previous version is saved next to it, e.g.
`jukebox.yaml.bak-v1-20261203-101500`. The file `jukebox.yaml` carries the version of its
structure in `config_version`; do not change it.

To see what the migration would change, or to migrate a copy of the settings:

```bash
~/RPi-Jukebox-RFID/tools/run_migrate_config.sh --dry-run
~/RPi-Jukebox-RFID/tools/run_migrate_config.sh -c /path/to/jukebox.yaml -l /path/to/logger.yaml
```

Changes from Version 3.6 to 3.7:

| Version 3.6 | Version 3.7 |
| --- | --- |
| `modules.named.player: playermpd` | `player.plugin` (MPD and Spotify) |
| `rpc.websocket_port` | `api.port` (HTTP API for the Web App) |
| `publishing.websocket_port` | removed |
| `timers.volume_fade_out` | `timers.volume_fadeout.default_timeout_sec` |
| `loggers.jb.pulse.event` (`logger.yaml`) | `loggers.jb.audio.event` |
| – | `players.spotify`, `logging.debug`, `jingle.play_startup_sound`, `jingle.play_shutdown_sound`, `playermpd.mpd_timeout` |
| `rpc.tcp_port`, `publishing.tcp_port` | removed with ZeroMQ, clients use the HTTP API on `api.port` |

### Undo an update

If the new version does not work, go back to the previous software. Replace `<date>` with the
date of the backup folder:

```bash
systemctl --user stop jukebox-daemon
cd ~
mv RPi-Jukebox-RFID RPi-Jukebox-RFID.failed
mv RPi-Jukebox-RFID.bak-<date> RPi-Jukebox-RFID
mv RPi-Jukebox-RFID.failed/shared RPi-Jukebox-RFID/
rm -rf RPi-Jukebox-RFID.failed
```

If the settings were migrated, restore the saved versions, e.g.:

```bash
cd ~/RPi-Jukebox-RFID/shared/settings
cp jukebox.yaml.bak-v1-<date> jukebox.yaml
```

The Python environment was moved to the new installation and removed with it. Run the
installer of the previous version with **Update** to recreate it and the system services
(`GIT_BRANCH` and the URL of the installer select the version).

### Developers: update with git

The installation is a git repository. Developers can update it with `git pull`. A git hook
then shows which commands are needed (system packages, Python requirements, Web App bundle).
The configuration is migrated when the Jukebox starts. This does not update system services
or configuration files outside `shared`; use the update script for that.

## Switch from Version 2

Version 3 is a new development and cannot update a Version 2 installation. You install Version 3
on a new SD card and take over your audio files, cards and settings. Keep the Version 2 SD card
until everything works: it is your backup.

1. **Install Version 3** on a new SD card with the newest Raspberry Pi OS Lite, see
   [Installation](installation.md). Version 3 needs Raspberry Pi OS Trixie. Version 2 images
   (Buster, Bullseye) cannot be used.
1. **Set up the RFID reader** during the installation. USB readers of Version 2 (they work
   like a keyboard) use the module `generic_usb`, RC522 readers `rc522_spi`, PN532 readers
   `pn532_i2c_py532`. See [RFID readers](../developers/rfid/README.md).
1. **Copy the audio files** to `~/RPi-Jukebox-RFID/shared/audiofolders` of the new box, with
   the Web App (upload of whole folders), [Samba](samba.md) or `rsync`. Keep the folder
   names: the cards refer to them.
1. **Import cards and settings** with the [import tool](import-v2.md). Connect the Version 2
   SD card with a USB card reader to the new box, check what would be imported and import:

    ```bash
    ./tools/run_import_v2.sh --v2 /media/pi/rootfs/home/pi/RPi-Jukebox-RFID
    systemctl --user stop jukebox-daemon
    ./tools/run_import_v2.sh --v2 /media/pi/rootfs/home/pi/RPi-Jukebox-RFID --apply
    systemctl --user start jukebox-daemon
    ```

1. **Test your cards.** Unknown cards show up in the Web App under *Cards* and can be assigned
   there. The import report lists the cards it could not take over.
1. **Set up what the import does not cover:**
   - Spotify: Version 3 uses librespot and needs a Spotify developer app, see [Spotify](spotify.md).
     Folders with `spotify.txt` play once Spotify is set up.
   - GPIO buttons and rotary encoders: see [GPIO](gpio.md). The Version 2 button
     configuration cannot be imported.
   - Audio output and Bluetooth: see [Audio](audio.md).
   - WLAN networks and the Web App password: in the Web App under *Settings*.

Differences you may notice:

- The Web App replaces the Version 2 web interface. It is also available on phones.
- Wifi cards, recording cards and the minimum volume of Version 2 are not available.
- Command cards are assigned in the Web App; there are no more special card IDs in files.
