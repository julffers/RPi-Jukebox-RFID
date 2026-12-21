# Settings in the Web App

Most settings that used to need an SSH login can be changed in the Web App under Settings.

## Cards

When registering a card, you can type its ID instead of swiping it, e.g. the IDs of your
Version 2 cards. Two switches per card set the options of the [card database](./card-database.md):

* **Repeat immediately** (`ignore_same_id_delay`): the card acts on every read, e.g. for a
  "volume up" card that is placed several times in a row.
* **Do nothing on removal** (`ignore_card_removal_action`): only for readers set to
  "place cards instead of swiping".

## More settings

The card "More settings" changes these options of `jukebox.yaml`:

| Web App | `jukebox.yaml` | Takes effect |
| --- | --- | --- |
| Set the volume at start | `pulse.startup_volume` | at the next start |
| Play the startup / shutdown sound | `jingle.play_startup_sound`, `jingle.play_shutdown_sound` | right away |
| Own volume for these sounds | `jingle.volume` | right away |
| "Next" at the end of the playlist | `playermpd.end_of_playlist_next_action` | after a restart |
| Language of announcements | `speaking_text.lang` | right away |
| Switch to Bluetooth when a device connects | `pulse.toggle_on_connect` | after a restart |
| Buttons of Bluetooth headphones | `bluetooth_audio_buttons.enable` | after a restart |
| Turn off WiFi power saving | `host.wlan_power.disable_power_down` | after a restart |

The Web App offers to restart the Jukebox service when needed.

## WiFi

The card "WiFi" lists the saved networks and adds new ones, from the networks in range or by
hand. A new network is only saved: the Phoniebox uses it when the current network is not in
range, e.g. at its new place. "Connect now" switches right away; the Web App loses its
connection then.

This needs NetworkManager (Raspberry Pi OS Bookworm and later) and passwordless `sudo` for the
user running the Jukebox, which is the default for the first user of Raspberry Pi OS.
The hotspot profile of the auto hotspot is not shown, and the network in use cannot be removed.

## System info and log

Settings → System info and log shows the device, versions, memory, power supply (under-voltage)
and parts of the Jukebox that failed to start, and the end of `app.log` and `errors.log`.
The complete files are at `http://<phoniebox>/api/v1/logs/app.log` and `.../errors.log`.

Debug messages are only written when switched on there (`logging.debug` in `jukebox.yaml`).
They help to find errors but mean many writes to the SD card, so switch them off afterwards.

## Access protection

A password protects the Web App and the HTTP API, e.g. so that children or guests do not change
settings. Each browser logs in once and stays logged in for half a year. Changing the password
logs out all other browsers. After 10 wrong passwords, logging in is blocked for a minute.

The password is stored as hash in `jukebox.yaml` (`webapp.access`). If you forgot it, remove the
`access` entry below `webapp` in `shared/settings/jukebox.yaml` and restart the Jukebox:

```bash
systemctl --user restart jukebox-daemon
```

Not covered by the password:

* The files of the Web App itself and the cover images: they contain no settings
* RFID cards, buttons and other controls on the box
* The [command line tools](cli-client.md) on the Phoniebox itself, which use their own access token
* MQTT, if enabled

The Web App uses plain HTTP: the password is sent unencrypted in your network.
