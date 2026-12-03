#!/usr/bin/env bash

# Tests for installation/update-jukebox.sh with a stub installer:
# - the saved options are passed on with the update settings (keep mode)
# - the RFID reader configuration is kept
# - branch/user overrides, confirmation and error handling

set -euo pipefail

SOURCE="${BASH_SOURCE[0]}"
SCRIPT_DIR="$(dirname "$SOURCE")"
REPOSITORY_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
UPDATE_SCRIPT="${REPOSITORY_ROOT}/installation/update-jukebox.sh"

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

TEST_ROOT=$(mktemp -d)
trap 'rm -rf "${TEST_ROOT}"' EXIT

# Commands the update must not run for real
STUB_BIN="${TEST_ROOT}/bin"
mkdir -p "${STUB_BIN}"
cat > "${STUB_BIN}/id" <<'EOF'
#!/usr/bin/env bash
if [[ "${1:-}" == "-u" ]]; then echo "${FAKE_UID:-1000}"; else /usr/bin/id "$@"; fi
EOF
cat > "${STUB_BIN}/sudo" <<'EOF'
#!/usr/bin/env bash
echo "sudo $*" >> "${TEST_ROOT}/sudo.log"
EOF
cat > "${STUB_BIN}/wget" <<'EOF'
#!/usr/bin/env bash
echo "wget $*" >> "${TEST_ROOT}/wget.log"
exit 1
EOF
chmod +x "${STUB_BIN}"/*
export PATH="${STUB_BIN}:${PATH}" TEST_ROOT

# Stub installer: records its arguments, environment and the config file
STUB_INSTALLER="${TEST_ROOT}/install-jukebox.sh"
cat > "${STUB_INSTALLER}" <<'EOF'
#!/usr/bin/env bash
echo "$*" > "${TEST_ROOT}/installer.args"
echo "${GIT_USER} ${GIT_BRANCH}" > "${TEST_ROOT}/installer.env"
cp "$2" "${TEST_ROOT}/installer.config"
exit "${STUB_INSTALLER_RESULT:-0}"
EOF

INSTALLATION_PATH="${TEST_ROOT}/RPi-Jukebox-RFID"
SETTINGS_PATH="${INSTALLATION_PATH}/shared/settings"
mkdir -p "${SETTINGS_PATH}" "${INSTALLATION_PATH}/src/jukebox/jukebox"
cat > "${INSTALLATION_PATH}/src/jukebox/jukebox/version.py" <<'EOF'
VERSION_MAJOR = 3
VERSION_MINOR = 7
VERSION_PATCH = 0
VERSION_EXTRA = "alpha"
EOF

run_update() {
    INSTALLATION_PATH="${INSTALLATION_PATH}" UPDATE_INSTALL_SCRIPT="${STUB_INSTALLER}" \
        bash "${UPDATE_SCRIPT}" "$@"
}

config_value() {
    # The last assignment wins, as when the installer sources the file
    (
        # shellcheck disable=SC1090
        source "${TEST_ROOT}/installer.config"
        echo "${!1-}"
    )
}

# --- Without saved options the update refuses and explains the way out ---
if output=$(run_update --yes 2>&1); then
    fail "an update without saved options was started"
fi
[[ "${output}" == *"choose 'Update'"* ]] || fail "missing hint for installations without saved options"

# --- Saved options are passed on, with the update settings ---
cat > "${SETTINGS_PATH}/install_options.env" <<'EOF'
# Options of the installation
GIT_USER=julffers
GIT_BRANCH=future3/main
ENABLE_SAMBA=true
SETUP_SPOTIFY=true
SPOTIFY_CLIENT_ID=0123456789abcdef
SPOTIFY_DEVICE_NAME=Annas\ Box
ENABLE_RFID_READER=true
RFID_READER_MODULE=generic_usb
EXISTING_INSTALL_ACTION=backup
EOF
touch "${SETTINGS_PATH}/rfid.yaml"

output=$(run_update --yes)
[[ "$(cat "${TEST_ROOT}/installer.args")" == "--config "*/install_config.env ]] || fail "the installer was not run with --config"
[[ "$(cat "${TEST_ROOT}/installer.env")" == "julffers future3/main" ]] || fail "the repository was not passed on"
[[ "$(config_value EXISTING_INSTALL_ACTION)" == "keep" ]] || fail "the update does not keep the data"
[[ "$(config_value UPDATE_RASPI_OS)" == "false" ]] || fail "the update must not upgrade the OS"
[[ "$(config_value ENABLE_SAMBA)" == "true" ]] || fail "saved option ENABLE_SAMBA was not passed on"
[[ "$(config_value SPOTIFY_DEVICE_NAME)" == "Annas Box" ]] || fail "saved option SPOTIFY_DEVICE_NAME was not passed on"
[[ "$(config_value ENABLE_RFID_READER)" == "false" ]] || fail "the existing reader configuration is not kept"
[[ "${output}" == *"Installed version: 3.7.0-alpha"* ]] || fail "the installed version is not shown"
[[ "${output}" == *"Please reboot"* ]] || fail "missing reboot hint"
[[ ! -e "${TEST_ROOT}/sudo.log" ]] || fail "rebooted without --reboot"
# The temporary config is removed again
[[ ! -e "$(cut -d' ' -f2 "${TEST_ROOT}/installer.args")" ]] || fail "the temporary config was not removed"

# --- Without rfid.yaml the reader is set up with the saved module ---
rm -f "${SETTINGS_PATH}/rfid.yaml"
run_update --yes >/dev/null
[[ "$(config_value ENABLE_RFID_READER)" == "true" ]] || fail "the reader setup was skipped without rfid.yaml"
[[ "$(config_value RFID_READER_MODULE)" == "generic_usb" ]] || fail "the reader module was not passed on"

# An interactive installation has no module: nothing to set up
sed -i 's/^RFID_READER_MODULE=.*/RFID_READER_MODULE=/' "${SETTINGS_PATH}/install_options.env"
run_update --yes >/dev/null
[[ "$(config_value ENABLE_RFID_READER)" == "false" ]] || fail "a reader without module was enabled"

# --- Branch and user overrides ---
run_update --yes --branch future3/develop --user someone >/dev/null
[[ "$(cat "${TEST_ROOT}/installer.env")" == "someone future3/develop" ]] || fail "the overrides were not used"
[[ "$(config_value GIT_BRANCH)" == "future3/develop" ]] || fail "the branch override is not in the config"
if run_update --yes --branch 'main;rm -rf' >/dev/null 2>&1; then
    fail "an invalid branch was accepted"
fi

# --- Confirmation ---
rm -f "${TEST_ROOT}/installer.args"
if run_update <<< "n" >/dev/null; then
    fail "the update did not stop when it was declined"
fi
[[ ! -e "${TEST_ROOT}/installer.args" ]] || fail "the installer ran although the update was declined"
run_update <<< $'y\nn' >/dev/null
[[ -e "${TEST_ROOT}/installer.args" ]] || fail "the installer did not run after confirmation"
[[ ! -e "${TEST_ROOT}/sudo.log" ]] || fail "rebooted although declined"
run_update --yes --reboot >/dev/null
[[ "$(cat "${TEST_ROOT}/sudo.log")" == "sudo reboot" ]] || fail "--reboot did not reboot"
rm -f "${TEST_ROOT}/sudo.log"

# --- A failing installer fails the update ---
if STUB_INSTALLER_RESULT=3 run_update --yes >/dev/null 2>&1; then
    fail "a failed installation was reported as success"
fi

# --- Root is refused ---
if FAKE_UID=0 run_update --yes >/dev/null 2>&1; then
    fail "the update ran as root"
fi

# --- Without UPDATE_INSTALL_SCRIPT the installer of the target branch is downloaded ---
if INSTALLATION_PATH="${INSTALLATION_PATH}" bash "${UPDATE_SCRIPT}" --yes >/dev/null 2>&1; then
    fail "a failed download was reported as success"
fi
grep -q "raw.githubusercontent.com/julffers/RPi-Jukebox-RFID/future3/main/installation/install-jukebox.sh" \
    "${TEST_ROOT}/wget.log" || fail "the installer was not downloaded from the saved branch"

echo "Update script tests passed"
