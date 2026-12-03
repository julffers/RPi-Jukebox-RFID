#!/usr/bin/env bash
# Update the Phoniebox to the latest version of its branch
#
#   bash ~/RPi-Jukebox-RFID/installation/update-jukebox.sh
#
# The update runs the installer of the new version again, without questions,
# with the options of the previous installation (shared/settings/install_options.env).
# The 'shared' folder (settings, cards, audio files, playlists) is kept and the
# configuration is migrated to the new version. The RFID reader configuration
# is kept as it is.
#
# Options:
#   --branch <branch>  update from another branch (e.g. future3/develop)
#   --user <user>      update from another GitHub user (fork)
#   -y, --yes          do not ask for confirmation
#   --reboot           reboot after a successful update without asking
#
# UPDATE_INSTALL_SCRIPT=<file> uses a local installer instead of downloading
# it (used by the CI tests).

set -u

SCRIPT_PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALLATION_PATH="${INSTALLATION_PATH:-$(dirname "${SCRIPT_PATH}")}"
SETTINGS_PATH="${INSTALLATION_PATH}/shared/settings"
OPTIONS_FILE="${SETTINGS_PATH}/install_options.env"
GIT_REPO_NAME="RPi-Jukebox-RFID"

ASSUME_YES=false
REBOOT=ask
BRANCH_OVERRIDE=""
USER_OVERRIDE=""

usage() {
    echo "Usage: $0 [--branch <branch>] [--user <github user>] [-y|--yes] [--reboot]"
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --branch)
            BRANCH_OVERRIDE="${2:-}"
            shift 2 || { usage; exit 1; }
            ;;
        --user)
            USER_OVERRIDE="${2:-}"
            shift 2 || { usage; exit 1; }
            ;;
        -y|--yes)
            ASSUME_YES=true
            shift
            ;;
        --reboot)
            REBOOT=yes
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            usage
            exit 1
            ;;
    esac
done

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

installed_version() {
    local version_file="${INSTALLATION_PATH}/src/jukebox/jukebox/version.py"
    local major minor patch extra
    major=$(sed -n 's/^VERSION_MAJOR = \([0-9]*\).*/\1/p' "${version_file}" 2>/dev/null)
    minor=$(sed -n 's/^VERSION_MINOR = \([0-9]*\).*/\1/p' "${version_file}" 2>/dev/null)
    patch=$(sed -n 's/^VERSION_PATCH = \([0-9]*\).*/\1/p' "${version_file}" 2>/dev/null)
    extra=$(sed -n 's/^VERSION_EXTRA = "\(.*\)".*/\1/p' "${version_file}" 2>/dev/null)
    if [[ -z "${major}" ]]; then
        echo "unknown"
    else
        echo "${major}.${minor}.${patch}${extra:+-${extra}}"
    fi
}

[[ "$(id -u)" -ne 0 ]] || fail "Do not run the update as root or with sudo. Run it as your normal user."
[[ -d "${INSTALLATION_PATH}/shared" ]] || fail "No Phoniebox installation found at ${INSTALLATION_PATH}."
if [[ ! -f "${OPTIONS_FILE}" ]]; then
    fail "The options of the previous installation are unknown (${OPTIONS_FILE} is missing).
This installation is older than the update function. Run the installer once more
and choose 'Update' when it finds the existing installation:
  cd; bash <(wget -qO- https://raw.githubusercontent.com/julffers/RPi-Jukebox-RFID/future3/main/installation/install-jukebox.sh)"
fi

# Read the saved options in a subshell: only the repository is needed here
# shellcheck disable=SC1090
saved_user=$(. "${OPTIONS_FILE}" && echo "${GIT_USER:-}")
# shellcheck disable=SC1090
saved_branch=$(. "${OPTIONS_FILE}" && echo "${GIT_BRANCH:-}")
# shellcheck disable=SC1090
saved_rfid_module=$(. "${OPTIONS_FILE}" && echo "${RFID_READER_MODULE:-}")
UPDATE_GIT_USER="${USER_OVERRIDE:-${saved_user:-julffers}}"
UPDATE_GIT_BRANCH="${BRANCH_OVERRIDE:-${saved_branch:-future3/main}}"

if [[ ! "${UPDATE_GIT_USER}" =~ ^[A-Za-z0-9-]+$ ]]; then
    fail "Invalid GitHub user '${UPDATE_GIT_USER}'."
fi
if [[ ! "${UPDATE_GIT_BRANCH}" =~ ^[A-Za-z0-9._/-]+$ ]]; then
    fail "Invalid branch '${UPDATE_GIT_BRANCH}'."
fi

WORK_DIR=$(mktemp -d)
trap 'rm -rf "${WORK_DIR}"' EXIT
UPDATE_CONFIG="${WORK_DIR}/install_config.env"

{
    cat "${OPTIONS_FILE}"
    echo ""
    echo "# Update settings"
    printf 'GIT_USER=%q\n' "${UPDATE_GIT_USER}"
    printf 'GIT_BRANCH=%q\n' "${UPDATE_GIT_BRANCH}"
    echo "EXISTING_INSTALL_ACTION=keep"
    echo "UPDATE_RASPI_OS=false"
    # Keep the reader configuration: a new auto-detection could pick another
    # device or fail when the reader is not connected.
    if [[ -f "${SETTINGS_PATH}/rfid.yaml" ]]; then
        echo "ENABLE_RFID_READER=false"
    elif [[ -z "${saved_rfid_module}" ]]; then
        echo "ENABLE_RFID_READER=false"
    fi
} > "${UPDATE_CONFIG}"
chmod 600 "${UPDATE_CONFIG}"

echo "Phoniebox update
  Installation: ${INSTALLATION_PATH}
  Installed version: $(installed_version)
  Source: https://github.com/${UPDATE_GIT_USER}/${GIT_REPO_NAME} (${UPDATE_GIT_BRANCH})

The update reinstalls the software with the options of your last installation.
Settings, cards, audio files and playlists are kept. It takes about as long as
the installation (on a Pi Zero 2 W up to 30 minutes). The Jukebox is stopped
until the Pi has been rebooted."

if [[ "${ASSUME_YES}" != true ]]; then
    echo "Start the update? [y/N]"
    read -r response
    case "${response}" in
        [yY][eE][sS]|[yY]) ;;
        *) echo "Update aborted."; exit 1 ;;
    esac
fi

INSTALL_SCRIPT="${UPDATE_INSTALL_SCRIPT:-}"
if [[ -z "${INSTALL_SCRIPT}" ]]; then
    INSTALL_SCRIPT="${WORK_DIR}/install-jukebox.sh"
    url="https://raw.githubusercontent.com/${UPDATE_GIT_USER}/${GIT_REPO_NAME}/${UPDATE_GIT_BRANCH}/installation/install-jukebox.sh"
    wget -qO "${INSTALL_SCRIPT}" "${url}" || fail "Cannot download the installer from ${url}"
fi

# The installer runs from outside the installation folder, which it moves
cd "${HOME}" || fail "Cannot change to the home directory"
GIT_USER="${UPDATE_GIT_USER}" GIT_BRANCH="${UPDATE_GIT_BRANCH}" \
    bash "${INSTALL_SCRIPT}" --config "${UPDATE_CONFIG}"
result=$?

if [[ ${result} -ne 0 ]]; then
    echo "
ERROR: The update failed (exit code ${result}). See the install log in ${HOME}.
The previous software is in the newest ${INSTALLATION_PATH}.bak-* folder.
See documentation/builders/update.md, section 'Undo an update'." >&2
    exit "${result}"
fi

echo "Update to version $(installed_version) finished."
if [[ "${REBOOT}" == yes ]]; then
    sudo reboot
elif [[ "${ASSUME_YES}" != true ]]; then
    echo "Reboot now? [Y/n]"
    read -r response
    case "${response}" in
        [nN][oO]|[nN]) echo "Please reboot later: sudo reboot" ;;
        *) sudo reboot ;;
    esac
else
    echo "Please reboot to start the new version: sudo reboot"
fi
