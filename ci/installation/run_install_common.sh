#!/usr/bin/env bash

# Install Phoniebox and test it — in both installation modes.
# Used e.g. for tests on Docker.

# Objective:
# Test the common installation path (including autohotspot) in BOTH modes:
#   1. interactive     — the installer is driven by prompt answers (heredoc)
#   2. non-interactive — the same options are supplied via a flat KEY=VALUE
#                        config file (--config), over the first installation
#                        (keeps the shared folder and migrates the settings)
#   3. update          — installation/update-jukebox.sh with the saved options
# Keeping both modes in one script guarantees they stay consistent: the
# interactive answers and the non-interactive config describe the very same
# scenario and are defined side by side (see below).

set -euo pipefail

SOURCE="${BASH_SOURCE[0]}"
SCRIPT_DIR="$(dirname "$SOURCE")"
LOCAL_INSTALL_SCRIPT_PATH="${INSTALL_SCRIPT_PATH:-${SCRIPT_DIR}/../../installation}"
LOCAL_INSTALL_SCRIPT_PATH="${LOCAL_INSTALL_SCRIPT_PATH%/}"
INSTALL_SCRIPT="${LOCAL_INSTALL_SCRIPT_PATH}/install-jukebox.sh"

# ---------------------------------------------------------------------------
# Common test scenario — the single source of truth for both modes.
#
# Non-interactive config value       Interactive answer (prompt order):
#   welcome                                y - start setup
#   ENABLE_STATIC_IP=false                 n - use static ip
#   ENABLE_AUTOHOTSPOT=true                y - setup autohotspot
#   (autohotspot sub-prompt)               n -   change default configuration
#   DISABLE_BLUETOOTH=false                n - deactivate bluetooth
#   DISABLE_ONBOARD_AUDIO=false            n - disable on-chip audio
#   SETUP_SPOTIFY=false                    n - setup Spotify
#   ENABLE_RFID_READER=false               n - setup rfid reader
#   ENABLE_SAMBA=true                      y - setup samba
#   ENABLE_WEBAPP=true                     y - setup webapp
#   ENABLE_WEBAPP_PROD_DOWNLOAD=true       - - exact Web App bundle download (forced)
#   ENABLE_KIOSK_MODE=false                n - setup kiosk mode
#   EXISTING_INSTALL_ACTION=keep           n - reboot
#
# The mpd overwrite prompt only appears with an existing installation, which
# is not the case for the interactive run on the fresh test image.
# ---------------------------------------------------------------------------

SCENARIO_CONFIG="$(mktemp)"
trap 'rm -f "${SCENARIO_CONFIG}"' EXIT

cat > "${SCENARIO_CONFIG}" <<'EOF'
ENABLE_STATIC_IP=false
ENABLE_AUTOHOTSPOT=true
DISABLE_BLUETOOTH=false
DISABLE_ONBOARD_AUDIO=false
SETUP_SPOTIFY=false
ENABLE_RFID_READER=false
ENABLE_SAMBA=true
ENABLE_WEBAPP=true
ENABLE_WEBAPP_PROD_DOWNLOAD=true
ENABLE_KIOSK_MODE=false
EXISTING_INSTALL_ACTION=keep
EOF

# Interactive answers, in prompt order (see scenario above).
export ENABLE_WEBAPP_PROD_DOWNLOAD=true
INTERACTIVE_ANSWERS='y
n
y
n
n
n
n
n
y
y
n
n
'

# --- Mode 1: interactive ---------------------------------------------------
echo "--- Running common install scenario (interactive mode) ---"
"${INSTALL_SCRIPT}" <<< "${INTERACTIVE_ANSWERS}"

INSTALLATION_PATH="${HOME}/RPi-Jukebox-RFID"
SETTINGS_PATH="${INSTALLATION_PATH}/shared/settings"

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

[[ -f "${SETTINGS_PATH}/install_options.env" ]] || fail "the installation options were not saved"

# User data and a configuration as written by Jukebox 3.6 (no config_version,
# old player module) that the next runs must keep and migrate
mkdir -p "${INSTALLATION_PATH}/shared/audiofolders/CI Album"
echo "ci" > "${INSTALLATION_PATH}/shared/audiofolders/CI Album/marker.txt"
echo "'1234': {}" > "${SETTINGS_PATH}/cards.yaml"
sed -i -e '/^config_version:/d' \
       -e 's/^  box_name: .*/  box_name: CI Box/' \
       -e 's/^    player: player.plugin/    player: playermpd/' \
       "${SETTINGS_PATH}/jukebox.yaml"

check_kept_data() {
    local run="$1"
    [[ "$(cat "${INSTALLATION_PATH}/shared/audiofolders/CI Album/marker.txt")" == "ci" ]] \
        || fail "${run}: the audio files were not kept"
    grep -q "^'1234'" "${SETTINGS_PATH}/cards.yaml" || fail "${run}: the card database was not kept"
    grep -q "^  box_name: CI Box" "${SETTINGS_PATH}/jukebox.yaml" || fail "${run}: the settings were not kept"
    grep -q "^config_version: 2" "${SETTINGS_PATH}/jukebox.yaml" || fail "${run}: the settings were not migrated"
    grep -q "^    player: player.plugin" "${SETTINGS_PATH}/jukebox.yaml" || fail "${run}: the player module was not migrated"
    [[ -d "${INSTALLATION_PATH}/.venv" ]] || fail "${run}: no Python environment"
    [[ -f "${SETTINGS_PATH}/install_options.env" ]] || fail "${run}: the installation options were not saved"
}

# --- Mode 2: non-interactive ----------------------------------------------
# Re-runs the same scenario non-interactively over the installation from the
# interactive run above. EXISTING_INSTALL_ACTION=keep reinstalls the software
# and keeps the shared folder.
echo "--- Running common install scenario (non-interactive mode) ---"
"${INSTALL_SCRIPT}" --config "${SCENARIO_CONFIG}"
check_kept_data "non-interactive reinstall"

# --- Mode 3: update ----------------------------------------------------------
# The update runs the installer again with the saved options
echo "--- Running the update ---"
sed -i -e '/^config_version:/d' "${SETTINGS_PATH}/jukebox.yaml"
UPDATE_INSTALL_SCRIPT="${INSTALL_SCRIPT}" bash "${INSTALLATION_PATH}/installation/update-jukebox.sh" --yes
check_kept_data "update"
[[ "$(find "${HOME}" -maxdepth 1 -name 'RPi-Jukebox-RFID.bak-*' | wc -l)" -eq 2 ]] \
    || fail "the previous installations were not kept as backups"
echo "--- Install, reinstall and update passed ---"
