#!/usr/bin/env bash
# One-line install script for the Jukebox Version 3
#
# To install, simply execute
# cd; bash <(wget -qO- https://raw.githubusercontent.com/julffers/RPi-Jukebox-RFID/future3/develop/installation/install-jukebox.sh)
#
# If you want to get a specific branch or a different repository (mainly for developers)
# you may specify them like this
# cd; GIT_USER='julffers' GIT_BRANCH='future3/develop' bash <(wget -qO- https://raw.githubusercontent.com/julffers/RPi-Jukebox-RFID/future3/develop/installation/install-jukebox.sh)
#
export LC_ALL=C

# Set Repo variables if not specified when calling the script
GIT_USER=${GIT_USER:-"julffers"}
GIT_BRANCH=${GIT_BRANCH:-"future3/main"}

# === Non-interactive installation support ===
# In non-interactive mode all options are supplied via a flat KEY=VALUE
# config file (install_config.env) which is passed as:
#   bash install-jukebox.sh --config /tmp/install_config.env
# This skips all interactive 'read' prompts and installs with the supplied options.
# Values already provided through the environment (the documented env-var-only
# variant: NON_INTERACTIVE=true ...) are honoured; command-line options below
# take precedence.
INSTALL_CONFIG_FILE="${INSTALL_CONFIG_FILE:-}"
NON_INTERACTIVE="${NON_INTERACTIVE:-false}"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --config)
            INSTALL_CONFIG_FILE="$2"
            NON_INTERACTIVE=true
            shift 2
            ;;
        --non-interactive)
            NON_INTERACTIVE=true
            shift
            ;;
        *)
            echo "Unknown option: $1"
            echo "Usage: $0 [--config <file>] [--non-interactive]"
            exit 1
            ;;
    esac
done

# Constants
GIT_REPO_NAME="RPi-Jukebox-RFID"
GIT_URL="https://github.com/${GIT_USER}/${GIT_REPO_NAME}"

CURRENT_USER="${SUDO_USER:-$(whoami)}"
CURRENT_USER_GROUP=$(id -gn "$CURRENT_USER")
HOME_PATH=$(getent passwd "$CURRENT_USER" | cut -d: -f6)

INSTALLATION_PATH="${HOME_PATH}/${GIT_REPO_NAME}"
INSTALL_ID=$(date +%s)
INSTALLATION_LOGFILE="${HOME_PATH}/INSTALL-${INSTALL_ID}.log"

# Manipulate file descriptor for logging
_setup_logging(){
    if [ "$CI_RUNNING" == "true" ]; then
        exec 3>&1 2>&1
    else
        exec 3>&1 1>>"${INSTALLATION_LOGFILE}" 2>&1 || { echo "ERROR: Cannot create log file."; exit 1; }
    fi
    echo "Log start: ${INSTALL_ID}"
    # Publish the log file path to the console so a headless (non-interactive)
    # process can tail it for a detailed live log.
    print_lc "INSTALLATION_LOGFILE=${INSTALLATION_LOGFILE}"
}

# Function to log to both console and logfile
print_lc() {
  local message="$1"
  echo -e "$message" | tee /dev/fd/3
}

# Function to log to logfile only
log() {
  local message="$1"
  echo -e "$message"
}

# Function to run a command where the output will be logged to both console and logfile
# Note: propagate the command's exit code via PIPESTATUS — a plain pipe to
# 'tee' would return tee's exit status (0) and silently hide failures.
run_and_print_lc() {
  "$@" | tee /dev/fd/3
  return "${PIPESTATUS[0]}"
}

# Function to log to console only
print_c() {
  local message="$1"
  echo -e "$message" 1>&3
}

# Function to clear console screen
clear_c() {
  clear 1>&3
}

# Generic emergency error handler that exits the script immediately
# Print additional custom message if passed as first argument
# Examples:
#   a command || exit_on_error
#   a command || exit_on_error "Execution of command failed"
exit_on_error () {
  print_lc "\n****************************************"
  print_lc "ERROR OCCURRED!
A non-recoverable error occurred.
Check install log for details:"
  print_lc "$INSTALLATION_LOGFILE"
  print_lc "****************************************"
  if [[ -n $1 ]]; then
    print_lc "$1"
    print_lc "****************************************"
  fi
  log "Abort!"
  exit 1
}

# Load a non-interactive install configuration file (flat KEY=VALUE).
# Must run after _setup_logging (needs print_lc/log) and before
# _check_existing_installation (which consumes EXISTING_INSTALL_ACTION).
_load_install_config() {
    if [[ -n "$INSTALL_CONFIG_FILE" ]]; then
        if [[ ! -f "$INSTALL_CONFIG_FILE" ]]; then
            print_lc "ERROR: Config file not found: $INSTALL_CONFIG_FILE"
            exit 1
        fi
        print_lc "Loading install configuration from: $INSTALL_CONFIG_FILE"

        # The config file is a flat KEY=VALUE file (install_config.env); no YAML
        # parser is needed on the Pi — the values are simply sourced.
        # shellcheck disable=SC1090
        source "$INSTALL_CONFIG_FILE"
        NON_INTERACTIVE=true

        # GIT_USER/GIT_BRANCH may have been overridden by the config. GIT_URL
        # was computed above (before sourcing) and must be recomputed for forks.
        GIT_URL="https://github.com/${GIT_USER}/${GIT_REPO_NAME}"

        log "Configuration loaded from: $INSTALL_CONFIG_FILE"
    fi
}

# Ask what to do with an existing installation (interactive mode)
_query_existing_install_action() {
    print_c "
What do you want to do?
  1) Update: install the new software and keep your settings, cards,
     audio files and playlists (the 'shared' folder) [default]
  2) Fresh install: move the existing installation to a backup folder
     and start with the default settings
  3) Abort
Your choice? [1/2/3]"
    local response
    read -r response
    case "$response" in
        ""|1) EXISTING_INSTALL_ACTION=keep ;;
        2) EXISTING_INSTALL_ACTION=backup ;;
        *) print_lc "Installation aborted."
           exit 1 ;;
    esac
}

_check_existing_installation() {
    if [[ -e "${INSTALLATION_PATH}" ]]; then
        print_lc "
############## EXISTING INSTALLATION FOUND ##############
An existing installation was found at ${INSTALLATION_PATH}."

        if [[ "${NON_INTERACTIVE:-}" != "true" ]]; then
            _query_existing_install_action
        fi

        local action="${EXISTING_INSTALL_ACTION:-keep}"
        local ts backup_dir
        ts=$(date +%Y%m%d-%H%M%S)
        backup_dir="${INSTALLATION_PATH}.bak-${ts}"
        while [[ -e "${backup_dir}" ]]; do
            backup_dir="${backup_dir}-1"
        done
        case "${action}" in
            keep|backup|remove) ;;
            *)
                print_lc "Unknown EXISTING_INSTALL_ACTION '${action}' (use keep, backup or remove). Aborting."
                exit 1
                ;;
        esac

        # The Jukebox must not write to the files while they are moved
        systemctl --user stop jukebox-daemon.service >/dev/null 2>&1 || true

        case "${action}" in
            keep)
                print_lc "Updating: the software is reinstalled, the 'shared' folder is kept.
The previous software is moved to ${backup_dir}."
                mv "${INSTALLATION_PATH}" "${backup_dir}" || exit_on_error "Cannot move the existing installation."
                KEEP_DATA_FROM="${backup_dir}"
                ;;
            remove)
                print_lc "Removing existing installation (EXISTING_INSTALL_ACTION=remove)."
                rm -rf "${INSTALLATION_PATH}"
                ;;
            backup)
                print_lc "Backing up existing installation to ${backup_dir} (EXISTING_INSTALL_ACTION=backup)."
                mv "${INSTALLATION_PATH}" "${backup_dir}" || exit_on_error "Cannot move the existing installation."
                ;;
        esac
    fi
}

# Keep mode: move the user data of the previous installation into the new one.
# The settings are migrated later by the Jukebox core setup.
_restore_kept_data() {
    if [[ -z "${KEEP_DATA_FROM:-}" ]]; then
        return 0
    fi
    if [[ -d "${KEEP_DATA_FROM}/shared" ]]; then
        print_lc "Restoring the 'shared' folder (settings, cards, audio files, playlists)"
        rm -rf "${INSTALLATION_PATH}/shared"
        mv "${KEEP_DATA_FROM}/shared" "${INSTALLATION_PATH}/shared" \
            || exit_on_error "Cannot restore the 'shared' folder from ${KEEP_DATA_FROM}."
    fi
    # Reusing the Python environment saves a lot of time on small Pis. The
    # installation path is the same, so the absolute paths inside stay valid.
    if [[ -d "${KEEP_DATA_FROM}/.venv" ]]; then
        log "Reusing the Python virtual environment"
        mv "${KEEP_DATA_FROM}/.venv" "${INSTALLATION_PATH}/.venv" || log "Could not reuse the Python environment"
    fi
}

# Fail fast on an invalid non-interactive configuration instead of
# discovering the problem halfway through the installation (after the
# dependencies have already been installed).
_validate_noninteractive_config() {
    if [[ "${NON_INTERACTIVE:-}" != "true" ]]; then
        return 0
    fi
    # ENABLE_RFID_READER defaults to true (see 01_default_config.sh); at this
    # point the defaults are not sourced yet, so treat an unset variable as true.
    local enable_rfid_reader="${ENABLE_RFID_READER:-true}"
    if [[ "$enable_rfid_reader" == true && -z "${RFID_READER_MODULE:-}" ]]; then
        print_lc "ERROR: RFID reader is enabled (ENABLE_RFID_READER defaults to true) but no reader module was configured."
        print_lc "In non-interactive mode set RFID_READER_MODULE in your config file,"
        print_lc "or disable the reader setup with ENABLE_RFID_READER=false."
        exit 1
    fi
    if [[ "${SETUP_SPOTIFY:-false}" == true && -z "${SPOTIFY_CLIENT_ID:-}" ]]; then
        print_lc "ERROR: SETUP_SPOTIFY=true requires SPOTIFY_CLIENT_ID (client ID of your Spotify developer app)."
        exit 1
    fi
    # The dependency-handling mode must not prompt in non-interactive mode,
    # so 'query' is not allowed (it would block on a read prompt).
    if [[ -n "${RFID_READER_DEPS:-}" && "${RFID_READER_DEPS}" != "auto" && "${RFID_READER_DEPS}" != "no" ]]; then
        print_lc "ERROR: RFID_READER_DEPS must be 'auto' or 'no' in non-interactive mode (got '${RFID_READER_DEPS}')."
        print_lc "'query' would prompt for confirmation and is therefore not allowed."
        exit 1
    fi
}

# Phoniebox future3 runs on Raspberry Pi OS (Debian) 13 "Trixie" or later on
# a Raspberry Pi. Check this before anything is changed on the system.
# SKIP_SYSTEM_CHECK=true skips the check (at your own risk).
MIN_DEBIAN_VERSION=13
MIN_FREE_SPACE_MB=1024
_check_system() {
    if [[ "${SKIP_SYSTEM_CHECK:-false}" == "true" ]]; then
        print_lc "WARNING: System check skipped (SKIP_SYSTEM_CHECK=true)."
        return 0
    fi

    local errors=()
    local os_release="${OS_RELEASE_FILE:-/etc/os-release}"
    local os_id="" os_id_like="" os_version_id="" os_name=""
    if [[ -r "${os_release}" ]]; then
        # shellcheck disable=SC1090
        os_id=$(. "${os_release}"; echo "${ID:-}")
        os_id_like=$(. "${os_release}"; echo "${ID_LIKE:-}")
        os_version_id=$(. "${os_release}"; echo "${VERSION_ID:-}")
        os_name=$(. "${os_release}"; echo "${PRETTY_NAME:-${ID:-unknown}}")
    fi
    if [[ "${os_id}" != "debian" && "${os_id}" != "raspbian" && " ${os_id_like} " != *" debian "* ]]; then
        errors+=("Unsupported operating system '${os_name:-unknown}'. Use Raspberry Pi OS Lite (Trixie).")
    elif [[ ! "${os_version_id}" =~ ^[0-9]+$ ]] || (( os_version_id < MIN_DEBIAN_VERSION )); then
        errors+=("Unsupported operating system version '${os_name}'. Debian ${MIN_DEBIAN_VERSION} (Trixie) or later is required.")
    fi

    local machine
    machine=$(uname -m)
    case "${machine}" in
        armv7l|aarch64)
            ;;
        armv6l)
            print_lc "WARNING: ARMv6 model (Pi 1 / Zero 1) detected. The installation is slow and Spotify is not available."
            ;;
        x86_64)
            # The CI tests run in amd64 containers
            if [[ "${CI_RUNNING:-}" != "true" ]]; then
                errors+=("Unsupported architecture '${machine}'. Phoniebox runs on a Raspberry Pi (ARM).")
            fi
            ;;
        *)
            errors+=("Unsupported architecture '${machine}'. Phoniebox runs on a Raspberry Pi (ARM).")
            ;;
    esac

    if [[ "$(id -u)" -eq 0 ]]; then
        errors+=("Do not run the installer as root or with sudo. Run it as your normal user (e.g. 'pi').")
    fi

    local free_mb
    free_mb=$(df -Pm "${HOME_PATH}" 2>/dev/null | awk 'NR==2 {print $4}')
    if [[ "${free_mb}" =~ ^[0-9]+$ ]] && (( free_mb < MIN_FREE_SPACE_MB )); then
        errors+=("Not enough free disk space: ${free_mb} MB available, at least ${MIN_FREE_SPACE_MB} MB needed.")
    fi

    if [[ "${#errors[@]}" -gt 0 ]]; then
        print_lc "\n############## SYSTEM CHECK FAILED ##############"
        local error
        for error in "${errors[@]}"; do
            print_lc "ERROR: ${error}"
        done
        print_lc "Nothing was changed on your system.
To try it anyway, run the installer with SKIP_SYSTEM_CHECK=true (unsupported)."
        exit 1
    fi
    log "System check passed: ${os_name}, ${machine}, ${free_mb:-?} MB free"
}

_download_jukebox_source() {
  log "#########################################################"
  print_c "Downloading Phoniebox software from Github ..."
  print_lc "Download Source: ${GIT_URL}/${GIT_BRANCH}"

  cd "${HOME_PATH}" || exit_on_error "ERROR: Changing to home dir failed."
  wget -qO- "${GIT_URL}/tarball/${GIT_BRANCH}" | tar xz
  # Use case insensitive search/sed because user names in Git Hub are case insensitive
  local git_repo_download=$(find . -maxdepth 1 -type d -iname "${GIT_USER}-${GIT_REPO_NAME}-*")
  log "GIT REPO DOWNLOAD = $git_repo_download"
  GIT_HASH=$(echo "$git_repo_download" | sed -rn "s/.*${GIT_USER}-${GIT_REPO_NAME}-([0-9a-fA-F]+)/\1/ip")
  # Save the git hash for this particular download for later git repo initialization
  log "GIT HASH = $GIT_HASH"
  if [[ -z "${git_repo_download}" ]]; then
    exit_on_error "ERROR: Couldn't find git download."
  fi
  if [[ -z "${GIT_HASH}" ]]; then
    exit_on_error "ERROR: Couldn't determine git hash from download."
  fi
  mv "$git_repo_download" "$GIT_REPO_NAME" || exit_on_error "ERROR: Can't overwrite existing installation."
  log "\nDONE: Downloading Phoniebox software from Github"
  log "#########################################################"
}

_load_sources() {
    # Load / Source dependencies
    for i in "${INSTALLATION_PATH}"/installation/includes/*; do
        source "$i" || exit_on_error
    done

    for j in "${INSTALLATION_PATH}"/installation/routines/*; do
        source "$j" || exit_on_error
    done
}

### SETUP LOGGING
_setup_logging

### LOAD NON-INTERACTIVE CONFIG (if any)
_load_install_config

# Echo the effective repo (after any --config override) for log clarity.
echo GIT_BRANCH $GIT_BRANCH
echo GIT_URL $GIT_URL

### VALIDATE NON-INTERACTIVE CONFIG
_validate_noninteractive_config

### CHECK PREREQUISITE
_check_system
_check_existing_installation

### RUN INSTALLATION
log "Current User: $CURRENT_USER"
log "User home dir: $HOME_PATH"

_download_jukebox_source
_restore_kept_data
cd "${INSTALLATION_PATH}" || exit_on_error "ERROR: Changing to install dir failed."
_load_sources

if [[ -n "${KEEP_DATA_FROM:-}" ]]; then
    FIN_MESSAGE="Your settings, cards, audio files and playlists were kept.
The previous software is in ${KEEP_DATA_FROM}.
Delete it when everything works: rm -rf ${KEEP_DATA_FROM}"
fi

welcome
run_with_timer install
finish
