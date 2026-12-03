#!/usr/bin/env bash

# Tests for the non-interactive installation support:
# - 01_default_config.sh must not overwrite values set via --config/env (E1).
# - _option_*() functions must skip their interactive prompts when
#   NON_INTERACTIVE=true.
# - The non-interactive code paths in the install scripts: config file
#   loading, fail-fast validation, existing-installation handling,
#   welcome/finish prompt skipping, install() option consistency and RFID
#   reader module/params forwarding.

set -euo pipefail

SOURCE="${BASH_SOURCE[0]}"
SCRIPT_DIR="$(dirname "$SOURCE")"
REPOSITORY_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

# Stub the console/log helpers used by the installation routines
clear_c() { :; }
print_c() { :; }
log() { :; }
print_lc() { :; }

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

# --- 01_default_config.sh must NOT overwrite pre-set values ---
ENABLE_STATIC_IP="false"
ENABLE_SAMBA="true"
ENABLE_RFID_READER="false"
ENABLE_WEBAPP="false"
DISABLE_BLUETOOTH="false"
source "${REPOSITORY_ROOT}/installation/includes/01_default_config.sh"
[[ "${ENABLE_STATIC_IP}" == "false" ]]
[[ "${ENABLE_SAMBA}" == "true" ]]
[[ "${ENABLE_RFID_READER}" == "false" ]]
[[ "${ENABLE_WEBAPP}" == "false" ]]
[[ "${DISABLE_BLUETOOTH}" == "false" ]]

# Defaults still apply when a variable is unset
unset ENABLE_SAMBA
source "${REPOSITORY_ROOT}/installation/includes/01_default_config.sh"
[[ "${ENABLE_SAMBA}" == "false" ]]

# --- _option_*() skip prompts when NON_INTERACTIVE=true ---
source "${REPOSITORY_ROOT}/installation/routines/customize_options.sh"

NON_INTERACTIVE="true"

ENABLE_SAMBA="true"
_option_samba <<< ''
[[ "${ENABLE_SAMBA}" == "true" ]]   # untouched by the prompt

ENABLE_SAMBA="false"
_option_samba <<< 'y'
[[ "${ENABLE_SAMBA}" == "false" ]]  # still untouched

DISABLE_BLUETOOTH="false"
_option_bluetooth <<< ''
[[ "${DISABLE_BLUETOOTH}" == "false" ]]

ENABLE_WEBAPP="false"
_option_webapp <<< ''
[[ "${ENABLE_WEBAPP}" == "false" ]]

ENABLE_RFID_READER="false"
_option_rfid_reader <<< ''
[[ "${ENABLE_RFID_READER}" == "false" ]]

# --- _load_install_config(), _validate_noninteractive_config() and
#     _check_existing_installation() ---
# These functions are defined in install-jukebox.sh, which runs the actual
# installation when sourced directly. Extract only the function bodies.
source <(
    sed -n \
        -e '/^_load_install_config()/,/^}/p' \
        -e '/^_validate_noninteractive_config()/,/^}/p' \
        -e '/^_query_existing_install_action()/,/^}/p' \
        -e '/^_check_existing_installation()/,/^}/p' \
        -e '/^_restore_kept_data()/,/^}/p' \
        -e '/^_check_system()/,/^}/p' \
        -e '/^MIN_DEBIAN_VERSION=/p' \
        -e '/^MIN_FREE_SPACE_MB=/p' \
        "${REPOSITORY_ROOT}/installation/install-jukebox.sh"
)
declare -F _load_install_config >/dev/null || fail "could not extract _load_install_config"
declare -F _validate_noninteractive_config >/dev/null || fail "could not extract _validate_noninteractive_config"
declare -F _check_existing_installation >/dev/null || fail "could not extract _check_existing_installation"
declare -F _check_system >/dev/null || fail "could not extract _check_system"
declare -F _restore_kept_data >/dev/null || fail "could not extract _restore_kept_data"

TEST_ROOT=$(mktemp -d)
trap 'rm -rf "${TEST_ROOT}"' EXIT

GIT_REPO_NAME="RPi-Jukebox-RFID"
GIT_USER="MiczFlor"
GIT_BRANCH="future3/main"
GIT_URL="https://github.com/${GIT_USER}/${GIT_REPO_NAME}"

# A flat KEY=VALUE config file is sourced and enables non-interactive mode
INSTALL_CONFIG_FILE="${TEST_ROOT}/install_config.env"
cat > "${INSTALL_CONFIG_FILE}" <<'EOF'
GIT_USER="fork-user"
GIT_BRANCH="feature/test"
ENABLE_SAMBA=true
ENABLE_WEBAPP=true
EXISTING_INSTALL_ACTION=remove
EOF

_load_install_config
[[ "${NON_INTERACTIVE}" == "true" ]]          || fail "NON_INTERACTIVE was not enabled"
[[ "${GIT_USER}" == "fork-user" ]]            || fail "GIT_USER was not loaded from the config"
[[ "${GIT_BRANCH}" == "feature/test" ]]       || fail "GIT_BRANCH was not loaded from the config"
[[ "${GIT_URL}" == "https://github.com/fork-user/RPi-Jukebox-RFID" ]] \
    || fail "GIT_URL was not recomputed after the config override"
[[ "${ENABLE_SAMBA}" == "true" ]]             || fail "ENABLE_SAMBA was not loaded from the config"
[[ "${ENABLE_WEBAPP}" == "true" ]]            || fail "ENABLE_WEBAPP was not loaded from the config"

# A missing config file aborts
INSTALL_CONFIG_FILE="${TEST_ROOT}/missing.env"
if ( _load_install_config ) >/dev/null 2>&1; then
    fail "a missing config file was accepted"
fi
INSTALL_CONFIG_FILE=""

# Existing installation handling in non-interactive mode
INSTALLATION_PATH="${TEST_ROOT}/existing"
NON_INTERACTIVE=true
systemctl() { :; }
backups() { find "${TEST_ROOT}" -maxdepth 1 -name 'existing.bak-*' | sort; }

mkdir -p "${INSTALLATION_PATH}"
EXISTING_INSTALL_ACTION=remove
_check_existing_installation
[[ ! -e "${INSTALLATION_PATH}" ]] || fail "EXISTING_INSTALL_ACTION=remove did not delete the installation"
[[ -z "$(backups)" ]] || fail "EXISTING_INSTALL_ACTION=remove created a backup"

mkdir -p "${INSTALLATION_PATH}"
EXISTING_INSTALL_ACTION=backup
KEEP_DATA_FROM=""
_check_existing_installation
[[ ! -e "${INSTALLATION_PATH}" ]] || fail "EXISTING_INSTALL_ACTION=backup did not move the installation"
[[ "$(backups | wc -l)" -eq 1 ]] || fail "EXISTING_INSTALL_ACTION=backup did not create a backup directory"
[[ -z "${KEEP_DATA_FROM}" ]] || fail "EXISTING_INSTALL_ACTION=backup must not keep the data"
rm -rf "${TEST_ROOT}"/existing.bak-*

mkdir -p "${INSTALLATION_PATH}"
EXISTING_INSTALL_ACTION=bogus
if ( _check_existing_installation ) >/dev/null 2>&1; then
    fail "an unknown EXISTING_INSTALL_ACTION was accepted"
fi
[[ -d "${INSTALLATION_PATH}" ]] || fail "an unknown EXISTING_INSTALL_ACTION changed the installation"

# keep (the default) moves the installation aside and restores the user data
unset EXISTING_INSTALL_ACTION
mkdir -p "${INSTALLATION_PATH}/shared/settings" "${INSTALLATION_PATH}/shared/audiofolders/Album" "${INSTALLATION_PATH}/.venv/bin"
echo "card" > "${INSTALLATION_PATH}/shared/settings/cards.yaml"
echo "song" > "${INSTALLATION_PATH}/shared/audiofolders/Album/song.mp3"
echo "python" > "${INSTALLATION_PATH}/.venv/bin/python"
KEEP_DATA_FROM=""
_check_existing_installation
[[ ! -e "${INSTALLATION_PATH}" ]] || fail "keep did not move the installation"
[[ "${KEEP_DATA_FROM}" == "$(backups)" ]] || fail "keep did not remember the previous installation"
# The new download brings an empty shared folder
mkdir -p "${INSTALLATION_PATH}/shared/settings" "${INSTALLATION_PATH}/src"
touch "${INSTALLATION_PATH}/shared/settings/.gitkeep"
_restore_kept_data
[[ "$(cat "${INSTALLATION_PATH}/shared/settings/cards.yaml")" == "card" ]] || fail "keep lost the settings"
[[ "$(cat "${INSTALLATION_PATH}/shared/audiofolders/Album/song.mp3")" == "song" ]] || fail "keep lost the audio files"
[[ "$(cat "${INSTALLATION_PATH}/.venv/bin/python")" == "python" ]] || fail "keep did not reuse the venv"
[[ -d "${INSTALLATION_PATH}/src" ]] || fail "keep removed the new software"
[[ ! -e "${KEEP_DATA_FROM}/shared" ]] || fail "keep left the shared folder in the backup"
rm -rf "${INSTALLATION_PATH}" "${TEST_ROOT}"/existing.bak-*

# Without a kept installation, the restore does nothing
mkdir -p "${INSTALLATION_PATH}/shared/settings"
KEEP_DATA_FROM=""
_restore_kept_data
[[ -d "${INSTALLATION_PATH}/shared/settings" ]] || fail "restore without keep changed the installation"

# The interactive flow asks what to do
NON_INTERACTIVE=false
EXISTING_INSTALL_ACTION=""
if ( _check_existing_installation <<< "3" ) >/dev/null 2>&1; then
    fail "aborting at the existing installation prompt did not stop the installer"
fi
[[ -d "${INSTALLATION_PATH}" ]] || fail "aborting changed the installation"
_check_existing_installation <<< "2"
[[ "${EXISTING_INSTALL_ACTION}" == "backup" ]] || fail "choice 2 did not select backup"
[[ ! -e "${INSTALLATION_PATH}" ]] || fail "choice 2 did not move the installation"
mkdir -p "${INSTALLATION_PATH}"
KEEP_DATA_FROM=""
_check_existing_installation <<< ""
[[ "${EXISTING_INSTALL_ACTION}" == "keep" ]] || fail "the default choice is not keep"
[[ -n "${KEEP_DATA_FROM}" ]] || fail "the default choice did not keep the data"
rm -rf "${INSTALLATION_PATH}" "${TEST_ROOT}"/existing.bak-*
NON_INTERACTIVE=true
KEEP_DATA_FROM=""
unset EXISTING_INSTALL_ACTION
unset -f systemctl backups

# --- _check_system() rejects unsupported systems before any change ---
OS_RELEASE_FILE="${TEST_ROOT}/os-release"
HOME_PATH="${TEST_ROOT}"
FAKE_MACHINE=aarch64
FAKE_UID=1000
FAKE_FREE_MB=5000
uname() { echo "${FAKE_MACHINE}"; }
id() { echo "${FAKE_UID}"; }
df() { printf 'Filesystem 1M-blocks Used Available Capacity Mounted\n/dev/root 30000 1000 %s 4%% /\n' "${FAKE_FREE_MB}"; }
write_os_release() { printf 'PRETTY_NAME="%s"\nID=%s\nVERSION_ID="%s"\n' "$1" "$2" "$3" > "${OS_RELEASE_FILE}"; }
expect_system_check_failure() {
    if ( _check_system ) >/dev/null 2>&1; then
        fail "system check accepted: $1"
    fi
}

write_os_release "Debian GNU/Linux 13 (trixie)" debian 13
_check_system
write_os_release "Raspbian GNU/Linux 13 (trixie)" raspbian 13
_check_system
write_os_release "Debian GNU/Linux 14 (forky)" debian 14
_check_system
write_os_release "Debian GNU/Linux 12 (bookworm)" debian 12
expect_system_check_failure "Debian 12"
write_os_release "Ubuntu 24.04" ubuntu 24.04
expect_system_check_failure "Ubuntu"
write_os_release "Debian GNU/Linux trixie/sid" debian ""
expect_system_check_failure "a missing version"
rm -f "${OS_RELEASE_FILE}"
expect_system_check_failure "a missing os-release"

write_os_release "Debian GNU/Linux 13 (trixie)" debian 13
FAKE_MACHINE=armv7l; _check_system
FAKE_MACHINE=armv6l; _check_system
FAKE_MACHINE=x86_64
expect_system_check_failure "x86_64 outside CI"
( CI_RUNNING=true; _check_system ) || fail "x86_64 was rejected in CI"
FAKE_MACHINE=riscv64
expect_system_check_failure "riscv64"
FAKE_MACHINE=aarch64

FAKE_UID=0
expect_system_check_failure "running as root"
FAKE_UID=1000

FAKE_FREE_MB=500
expect_system_check_failure "too little disk space"
FAKE_FREE_MB=5000

write_os_release "Debian GNU/Linux 12 (bookworm)" debian 12
( SKIP_SYSTEM_CHECK=true; _check_system ) || fail "SKIP_SYSTEM_CHECK=true did not skip the check"
unset -f uname id df write_os_release expect_system_check_failure
unset OS_RELEASE_FILE FAKE_MACHINE FAKE_UID FAKE_FREE_MB

# --- _validate_noninteractive_config() fails fast on a broken config ---
# ENABLE_RFID_READER is not set: the default (true) applies, so a missing
# RFID_READER_MODULE must abort before anything is installed.
NON_INTERACTIVE=true
unset ENABLE_RFID_READER RFID_READER_MODULE
if ( _validate_noninteractive_config ) >/dev/null 2>&1; then
    fail "a non-interactive config without RFID_READER_MODULE was accepted"
fi

# Explicitly enabled reader without a module aborts as well
ENABLE_RFID_READER=true
if ( _validate_noninteractive_config ) >/dev/null 2>&1; then
    fail "ENABLE_RFID_READER=true without RFID_READER_MODULE was accepted"
fi

# A disabled reader or a configured module pass the validation
ENABLE_RFID_READER=false
_validate_noninteractive_config

ENABLE_RFID_READER=true
RFID_READER_MODULE="pn532_i2c_py532"
_validate_noninteractive_config

# RFID_READER_DEPS accepts only 'auto'/'no' in non-interactive mode;
# 'query' would prompt and must be rejected
RFID_READER_DEPS="no"
_validate_noninteractive_config
RFID_READER_DEPS="query"
if ( _validate_noninteractive_config ) >/dev/null 2>&1; then
    fail "RFID_READER_DEPS=query was accepted in non-interactive mode"
fi
unset RFID_READER_DEPS
_validate_noninteractive_config

# Spotify needs the client ID of the user's developer app
SETUP_SPOTIFY=true
SPOTIFY_CLIENT_ID=""
if ( _validate_noninteractive_config ) >/dev/null 2>&1; then
    fail "SETUP_SPOTIFY=true without SPOTIFY_CLIENT_ID was accepted"
fi
SPOTIFY_CLIENT_ID="0123456789abcdef"
_validate_noninteractive_config
SETUP_SPOTIFY=false
SPOTIFY_CLIENT_ID=""

# Interactive mode is not affected by the non-interactive validation
unset ENABLE_RFID_READER RFID_READER_MODULE
NON_INTERACTIVE=false
_validate_noninteractive_config

# --- welcome() and finish() must not prompt in non-interactive mode ---
source "${REPOSITORY_ROOT}/installation/includes/03_welcome.sh"
source "${REPOSITORY_ROOT}/installation/includes/05_finish.sh"

CAPTURED=()
print_c() { CAPTURED+=("$1"); }
print_lc() { CAPTURED+=("$1"); }

read() {
    fail "read was called in non-interactive mode"
}
sudo() {
    fail "sudo was called in non-interactive mode"
}

NON_INTERACTIVE=true
INSTALLATION_LOGFILE="${TEST_ROOT}/install.log"
FIN_MESSAGE=""
CURRENT_IP_ADDRESS="127.0.0.1"

welcome
[[ "${CAPTURED[${#CAPTURED[@]}-1]}" == *"Starting installation"* ]] \
    || fail "welcome did not continue in non-interactive mode"

CAPTURED=()
finish
[[ "${CAPTURED[${#CAPTURED[@]}-1]}" == *"Reboot skipped (non-interactive mode)"* ]] \
    || fail "finish did not report the skipped reboot"

unset -f read sudo print_c print_lc
print_c() { :; }
print_lc() { :; }

# --- _run_setup_rfid_reader() forwards the module in non-interactive mode ---
source "${REPOSITORY_ROOT}/installation/routines/setup_rfid_reader.sh"

INSTALLATION_PATH="${TEST_ROOT}"
RFID_SCRIPT="${INSTALLATION_PATH}/installation/components/setup_rfid_reader.sh"
mkdir -p "$(dirname "${RFID_SCRIPT}")"
echo '#!/usr/bin/env bash' > "${RFID_SCRIPT}"

RUN_ARGS=()
run_and_print_lc() { RUN_ARGS+=("$*"); }
sudo() { :; }
exit_on_error() { echo "$*" >&2; exit 1; }

NON_INTERACTIVE=true
RFID_READER_MODULE="pn532_i2c_py532"
_run_setup_rfid_reader
[[ "${RUN_ARGS[${#RUN_ARGS[@]}-1]}" == "${RFID_SCRIPT} --reader pn532_i2c_py532 --deps auto --force" ]] \
    || fail "RFID reader module was not forwarded in non-interactive mode"

# RFID_READER_PARAMS are forwarded to the reader configuration tool
RFID_READER_MODULE="rc522_spi"
RFID_READER_PARAMS="spi_ce=0;pin_irq=24"
RUN_ARGS=()
_run_setup_rfid_reader
[[ "${RUN_ARGS[${#RUN_ARGS[@]}-1]}" == "${RFID_SCRIPT} --reader rc522_spi --deps auto --force --params spi_ce=0;pin_irq=24" ]] \
    || fail "RFID_READER_PARAMS were not forwarded in non-interactive mode"
unset RFID_READER_PARAMS

# RFID_READER_DEPS controls the dependency handling ('no' skips deps)
RFID_READER_MODULE="pn532_i2c_py532"
RFID_READER_DEPS="no"
RUN_ARGS=()
_run_setup_rfid_reader
[[ "${RUN_ARGS[${#RUN_ARGS[@]}-1]}" == "${RFID_SCRIPT} --reader pn532_i2c_py532 --deps no --force" ]] \
    || fail "RFID_READER_DEPS=no was not forwarded in non-interactive mode"
unset RFID_READER_DEPS

# An empty module aborts
RFID_READER_MODULE=""
if ( _run_setup_rfid_reader ) >/dev/null 2>&1; then
    fail "an empty RFID_READER_MODULE was accepted"
fi

# Interactive mode passes no reader arguments
NON_INTERACTIVE=false
RUN_ARGS=()
_run_setup_rfid_reader
[[ "${RUN_ARGS[${#RUN_ARGS[@]}-1]}" == "${RFID_SCRIPT}" ]] \
    || fail "interactive mode received unexpected reader arguments"

# A non-zero exit of the reader tool aborts the installation (the tool may
# reject e.g. a reader that cannot be configured without a terminal)
NON_INTERACTIVE=true
RFID_READER_MODULE="generic_usb"
run_and_print_lc() { RUN_ARGS+=("$*"); return 42; }
if ( _run_setup_rfid_reader ) >/dev/null 2>&1; then
    fail "a failing RFID reader configuration was accepted"
fi
run_and_print_lc() { RUN_ARGS+=("$*"); }

unset -f sudo run_and_print_lc exit_on_error

# --- install() enforces option consistency in non-interactive mode ---
source "${REPOSITORY_ROOT}/installation/routines/install.sh"

CALLED=()
customize_options() { CALLED+=("customize_options"); }
_configure_webapp_bundle_download() { CALLED+=("bundle_download"); }
show_slow_hardware_message() { :; }
prepare_dependencies() { :; }
set_raspi_config() { :; }
init_git_repo_from_tardir() { :; }
setup_jukebox_core() { :; }
setup_mpd() { :; }
setup_spotify() { :; }
setup_samba() { :; }
setup_jukebox_webapp() { :; }
setup_kiosk_mode() { :; }
setup_rfid_reader() { :; }
optimize_boot_time() { :; }
setup_autohotspot() { :; }
setup_postinstall() { :; }
save_install_options() { CALLED+=("save_options"); }
cleanup() { :; }
run_and_print_lc() { :; }

NON_INTERACTIVE=true
HIFIBERRY_BOARD=""
ENABLE_WEBAPP=false
ENABLE_KIOSK_MODE=true
ENABLE_AUTOHOTSPOT=true
ENABLE_STATIC_IP=true

install
[[ "${ENABLE_KIOSK_MODE}" == "false" ]] || fail "kiosk mode was not disabled without the WebApp"
[[ "${ENABLE_STATIC_IP}" == "false" ]]  || fail "static IP was not disabled with autohotspot"
[[ " ${CALLED[*]} " != *" customize_options "* ]] || fail "customize_options was called in non-interactive mode"
[[ " ${CALLED[*]} " == *" save_options "* ]] || fail "the installation options were not saved"

# The WebApp bundle normalization is re-applied when the WebApp is enabled
CALLED=()
ENABLE_WEBAPP=true
install
[[ " ${CALLED[*]} " == *" bundle_download "* ]] || fail "webapp bundle normalization was not applied"

# The interactive path still calls customize_options
CALLED=()
NON_INTERACTIVE=false
install
[[ " ${CALLED[*]} " == *" customize_options "* ]] || fail "customize_options was not called in interactive mode"

# install() validates the Spotify options in non-interactive mode
NON_INTERACTIVE=true
get_architecture() { echo "arm64"; }
exit_on_error() { echo "$*" >&2; exit 1; }
SETUP_SPOTIFY=true
SPOTIFY_CLIENT_ID="0123456789abcdef"
SPOTIFY_REDIRECT_URI=""
SPOTIFY_DEVICE_NAME="Phoniebox"
install
[[ "${SPOTIFY_REDIRECT_URI}" == "${SPOTIFY_DEFAULT_REDIRECT_URI}" ]] \
    || fail "the default Spotify redirect URI was not applied"
SPOTIFY_DEVICE_NAME='Box;rm'
if ( install ) >/dev/null 2>&1; then
    fail "an invalid SPOTIFY_DEVICE_NAME was accepted"
fi
SPOTIFY_DEVICE_NAME="Phoniebox"
get_architecture() { echo "armv6"; }
install
[[ "${SETUP_SPOTIFY}" == "false" ]] || fail "Spotify was not disabled on ARMv6"
unset -f get_architecture exit_on_error
SETUP_SPOTIFY=false

# --- save_install_options() writes options that can be sourced again ---
source "${REPOSITORY_ROOT}/installation/routines/install.sh"
SETTINGS_PATH="${TEST_ROOT}/settings"
mkdir -p "${SETTINGS_PATH}"
GIT_USER="julffers"
GIT_BRANCH="future3/main"
AUTOHOTSPOT_PASSWORD='Pass word$1"x'
SPOTIFY_DEVICE_NAME="Annas Box"
RFID_READER_PARAMS="device_name=IC Reader;key_check=true"
ENABLE_RFID_READER=true
unset HIFIBERRY_BOARD
save_install_options
options_file="${SETTINGS_PATH}/install_options.env"
[[ "$(stat -c %a "${options_file}")" == "600" ]] || fail "the options file is readable by others"
(
    unset GIT_USER AUTOHOTSPOT_PASSWORD SPOTIFY_DEVICE_NAME RFID_READER_PARAMS ENABLE_RFID_READER HIFIBERRY_BOARD
    # shellcheck disable=SC1090
    source "${options_file}"
    [[ "${GIT_USER}" == "julffers" ]] || fail "GIT_USER was not saved"
    [[ "${AUTOHOTSPOT_PASSWORD}" == 'Pass word$1"x' ]] || fail "special characters were not saved"
    [[ "${SPOTIFY_DEVICE_NAME}" == "Annas Box" ]] || fail "SPOTIFY_DEVICE_NAME was not saved"
    [[ "${RFID_READER_PARAMS}" == "device_name=IC Reader;key_check=true" ]] || fail "RFID_READER_PARAMS was not saved"
    [[ "${ENABLE_RFID_READER}" == "true" ]] || fail "ENABLE_RFID_READER was not saved"
    [[ -z "${HIFIBERRY_BOARD}" ]] || fail "an unset option was not saved as empty"
) || exit 1
grep -q "EXISTING_INSTALL_ACTION\|UPDATE_RASPI_OS" "${options_file}" && fail "one-off options must not be saved"

# --- _option_rfid_reader() keeps an existing reader configuration ---
source "${REPOSITORY_ROOT}/installation/routines/customize_options.sh"
NON_INTERACTIVE=false
touch "${SETTINGS_PATH}/rfid.yaml"
ENABLE_RFID_READER=true
_option_rfid_reader <<< ""
[[ "${ENABLE_RFID_READER}" == "false" ]] || fail "an existing reader configuration was not kept by default"
ENABLE_RFID_READER=true
_option_rfid_reader <<< "y"
[[ "${ENABLE_RFID_READER}" == "true" ]] || fail "the reader could not be configured again"
rm -f "${SETTINGS_PATH}/rfid.yaml"
ENABLE_RFID_READER=true
_option_rfid_reader <<< ""
[[ "${ENABLE_RFID_READER}" == "true" ]] || fail "a new reader is not set up by default"
NON_INTERACTIVE=true

echo "Non-interactive config tests passed"
