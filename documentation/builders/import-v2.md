# Import from Version 2

The import tool takes over the cards and settings of a Version 2 Phoniebox, so the cards you
already have keep working with Version 3.

## What is imported

| Version 2 | Version 3 |
| --- | --- |
| Folder cards (`shared/shortcuts/<card ID>`) | `play_card` with the same folder, played recursively like in Version 2 |
| Command cards (`settings/rfid_trigger_play.conf`) | The matching Version 3 command, see below |
| `folder.conf` in the audio folders | Folder options resume, shuffle, loop and single, and the resume position |
| `settings/Max_Volume_Limit` | `pulse.soft_max_volume` |
| `settings/Startup_Volume` (if not 0) | `pulse.startup_volume` |
| `settings/Idle_Time_Before_Shutdown` (minutes) | `timers.idle_shutdown.timeout_sec` (seconds) |
| `settings/Second_Swipe` | `playermpd.second_swipe_action.alias` |
| `settings/Audio_Volume_Change_Step` | Step of the volume up and down cards |

Command cards:

| Version 2 | Version 3 |
| --- | --- |
| `CMDVOLUP`, `CMDVOLDOWN` | `change_volume` with the Version 2 volume step |
| `CMDVOLxx`, `CMDMAXVOLxx` | `set_volume`, `set_soft_max_volume` |
| `CMDSTOP`, `CMDPAUSE`, `CMDPLAY` | `stop`, `pause`, `play` |
| `CMDNEXT`, `CMDPREV`, `CMDREWIND` | `next_song`, `prev_song`, `rewind` |
| `CMDSEEKFORW`, `CMDSEEKBACK` | `seek_forward`, `seek_back` (15 seconds) |
| `CMDMUTE`, `CMDSHUFFLE` | `toggle_mute`, `shuffle` |
| `CMDRANDCARD`, `CMDRANDFOLD`, `CMDRANDTRACK` | `play_random_card`, `play_random_folder`, `play_random_track` |
| `CMDSWITCHAUDIOIFACE`, `CMDBLUETOOTHTOGGLE` | `toggle_output` |
| `STOPAFTERx`, `SHUTDOWNAFTERx`, `SHUTDOWNVOLUMEREDUCTIONx` | `timer_stop_player`, `timer_shutdown`, `timer_fade_volume` |
| `CMDSHUTDOWN`, `CMDREBOOT`, `CMDREADWIFIIP` | `shutdown`, `reboot`, `say_my_ip` |
| `SYNCSHAREDFULL`, `SYNCSHAREDONRFIDSCANTOGGLE` | `sync_rfidcards_all`, `sync_rfidcards_change_on_rfid_scan` |

Not imported, the report lists them:

* Wifi cards (`ENABLEWIFI`, `DISABLEWIFI`, `TOGGLEWIFI`), recording cards (`RECORD…`) and `CMDPLAYCUSTOMPLS`
* `Min_Volume_Limit`, Version 3 has no minimum volume
* Cards whose folder no longer exists, and folder cards that are also command cards
  (Version 2 used them as command cards, so the folder never played)

Web radio (`livestream.txt`) and podcasts (`podcast.txt`) use the same files in Version 3.
Folders with `spotify.txt` are imported, they play once Spotify is set up.

## Usage

Copy the audio folders to the Version 3 music library first, e.g. with Samba or `rsync`.
The import needs the Version 2 installation directory, either on the old SD card
(mounted with a card reader) or as a copy of its `settings/` and `shared/` directories.

Show what would be imported, nothing is changed:

```bash
./tools/run_import_v2.sh --v2 /media/pi/rootfs/home/pi/RPi-Jukebox-RFID
```

If the audio folders of Version 2 are somewhere else, add `--v2-audiofolders <directory>`.

Stop the Jukebox, import and start it again:

```bash
systemctl --user stop jukebox-daemon
./tools/run_import_v2.sh --v2 /media/pi/rootfs/home/pi/RPi-Jukebox-RFID --apply
systemctl --user start jukebox-daemon
```

Cards and folder settings that already exist in Version 3 are kept. To replace them with the
Version 2 entries, add `--overwrite`. The tool keeps a copy of each file it changes next to it
(`<file>.before-v2-import-<date>`) in `shared/settings/`.

Running the import again changes nothing that was imported before.
