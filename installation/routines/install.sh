install() {
  clear_c
  # Only prompt for options in interactive mode. In non-interactive mode
  # (--config / --non-interactive) the options are supplied via a flat
  # KEY=VALUE config file or environment variables.
  if [[ "${NON_INTERACTIVE:-}" != "true" ]]; then
      customize_options
  else
      # Enforce option consistency and re-run the WebApp bundle normalization
      # that customize_options() would otherwise apply.
      if [[ "$ENABLE_WEBAPP" != "true" ]]; then
          ENABLE_KIOSK_MODE=false        # Kiosk mode requires the WebApp
      fi
      if [[ "$ENABLE_AUTOHOTSPOT" == "true" ]]; then
          ENABLE_STATIC_IP=false         # Autohotspot excludes static IP
      fi
      if [[ "$ENABLE_WEBAPP" == "true" ]]; then
          _configure_webapp_bundle_download
      fi
      # Validates the Spotify options (no prompt in non-interactive mode)
      _option_spotify
  fi
  clear_c
  show_slow_hardware_message
  prepare_dependencies
  set_raspi_config
  init_git_repo_from_tardir
  setup_jukebox_core
  setup_mpd
  setup_spotify
  setup_samba
  setup_jukebox_webapp
  # Audio HAT overlay — only when a board was selected. setup_hifiberry.sh
  # already supports non-interactive 'enable <board>'.
  if [[ -n "${HIFIBERRY_BOARD}" ]]; then
      (cd "${INSTALLATION_PATH}/installation/components" && \
          run_and_print_lc ./setup_hifiberry.sh enable "${HIFIBERRY_BOARD}")
  fi
  setup_kiosk_mode
  setup_rfid_reader
  optimize_boot_time
  setup_autohotspot
  setup_postinstall
  save_install_options
  cleanup
}

# Options of this installation. update-jukebox.sh runs the installer again
# with them. All values are quoted for bash, the file is only readable by
# the user (it may hold the autohotspot password).
INSTALL_OPTIONS_FILE_NAME="install_options.env"
INSTALL_OPTIONS=(
  GIT_USER GIT_BRANCH GIT_USE_SSH
  ENABLE_STATIC_IP
  ENABLE_AUTOHOTSPOT AUTOHOTSPOT_PROFILE AUTOHOTSPOT_SSID AUTOHOTSPOT_PASSWORD AUTOHOTSPOT_IP AUTOHOTSPOT_COUNTRYCODE
  DISABLE_BLUETOOTH DISABLE_BOOT_SCREEN DISABLE_BOOT_LOGS_PRINT DISABLE_ONBOARD_AUDIO HIFIBERRY_BOARD
  SETUP_MPD ENABLE_MPD_OVERWRITE_INSTALL
  SETUP_SPOTIFY LIBRESPOT_ALLOW_SOURCE_BUILD SPOTIFY_CLIENT_ID SPOTIFY_REDIRECT_URI SPOTIFY_DEVICE_NAME
  ENABLE_RFID_READER RFID_READER_MODULE RFID_READER_PARAMS RFID_READER_DEPS
  ENABLE_SAMBA ENABLE_WEBAPP ENABLE_WEBAPP_PROD_DOWNLOAD ENABLE_KIOSK_MODE
)

save_install_options() {
  local file="${SETTINGS_PATH}/${INSTALL_OPTIONS_FILE_NAME}"
  local name
  {
    echo "# Options of the installation on $(date '+%Y-%m-%d %H:%M'). Used by installation/update-jukebox.sh"
    for name in "${INSTALL_OPTIONS[@]}"; do
      printf '%s=%q\n' "${name}" "${!name-}"
    done
  } > "${file}" || exit_on_error "ERROR: Cannot save the installation options to ${file}"
  chmod 600 "${file}"
  log "Saved the installation options to ${file}"
}
