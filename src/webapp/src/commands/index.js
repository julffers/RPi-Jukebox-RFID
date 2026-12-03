const commands = {
  getSingleCoverArt: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'get_single_coverart',
  },
  getAlbumCoverArt: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'get_album_coverart',
  },
  directoryTreeOfAudiofolder: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'list_all_dirs',
  },
  albumList: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'list_albums',
  },
  librarySources: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'list_library_sources',
  },
  libraryItems: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'list_library_items',
  },
  songList: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'list_songs_by_artist_and_album',
  },
  getSongByUrl: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'get_song_by_url',
    argKeys: ['song_url', 'provider']
  },
  folderList: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'get_folder_content',
  },
  getFolderSettings: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'get_folder_settings',
  },
  setFolderSettings: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'set_folder_settings',
  },
  getSecondSwipeAction: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'get_second_swipe_action',
  },
  setSecondSwipeAction: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'set_second_swipe_action',
  },
  cardsList: {
    _package: 'cards',
    plugin: 'list_cards',
  },
  registerCard: {
    _package: 'cards',
    plugin: 'register_card',
  },
  deleteCard: {
    _package: 'cards',
    plugin: 'delete_card',
  },
  playerstatus: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'playerstatus'
  },

  // Player Actions
  play: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play',
  },
  play_single: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play_single',
    argKeys: ['song_url', 'provider']
  },
  play_card: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play_card',
    argKeys: ['folder', 'recursive'],
    argDefaults: { recursive: true },
  },
  play_folder: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play_folder',
    argKeys: ['folder', 'recursive'],
    argDefaults: { recursive: true },
  },
  play_album: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play_album',
    argKeys: ['albumartist', 'album', 'content_uri', 'provider']
  },
  pause: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'pause',
  },
  prev_song: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'prev',
  },
  next_song: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'next',
  },
  stop: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'stop',
  },
  rewind: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'rewind',
  },
  seek_forward: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'seek_forward',
  },
  seek_back: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'seek_back',
  },
  play_random_folder: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play_random_folder',
  },
  play_random_track: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play_random_track',
  },
  play_random_card: {
    _package: 'cards',
    plugin: 'play_random_card',
  },
  toggle_mute: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'toggle_mute',
  },
  play_next_folder: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play_next_folder',
  },
  play_prev_folder: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play_prev_folder',
  },
  toggle: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'toggle',
  },
  shuffle: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'shuffle',
    argKeys: ['option'],
  },
  repeat: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'repeat',
    argKeys: ['option'],
  },
  seek: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'seek',
  },

  // Volume
  setVolume: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'set_volume',
    argKeys: ['volume'],
  },
  getVolume: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'get_volume',
  },
  getMaxVolume: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'get_soft_max_volume',
  },
  setMaxVolume: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'set_soft_max_volume',
  },
  change_volume: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'change_volume',
    argKeys: ['step'],
  },
  toggleMuteVolume: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'mute',
  },
  getAudioOutputs: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'get_outputs',
  },
  setAudioOutput: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'set_output',
    argKeys: ['sink_index'],
  },
  toggle_output: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'toggle_output',
  },

  // Timers
  'timer_fade_volume.cancel': {
    _package: 'timers',
    plugin: 'timer_fade_volume',
    method: 'cancel',
  },
  'timer_fade_volume.get_state': {
    _package: 'timers',
    plugin: 'timer_fade_volume',
    method: 'get_state',
  },
  'timer_fade_volume': {
    _package: 'timers',
    plugin: 'timer_fade_volume',
    method: 'start',
    argKeys: ['wait_seconds', 'restart'],
    argDefaults: { restart: true },
  },
  'timer_shutdown.cancel': {
    _package: 'timers',
    plugin: 'timer_shutdown',
    method: 'cancel',
  },
  'timer_shutdown.get_state': {
    _package: 'timers',
    plugin: 'timer_shutdown',
    method: 'get_state',
  },
  'timer_shutdown': {
    _package: 'timers',
    plugin: 'timer_shutdown',
    method: 'start',
    argKeys: ['wait_seconds', 'restart'],
    argDefaults: { restart: true },
  },
  'timer_stop_player.cancel': {
    _package: 'timers',
    plugin: 'timer_stop_player',
    method: 'cancel',
  },
  'timer_stop_player.get_state': {
    _package: 'timers',
    plugin: 'timer_stop_player',
    method: 'get_state',
  },
  'timer_stop_player': {
    _package: 'timers',
    plugin: 'timer_stop_player',
    method: 'start',
    argKeys: ['wait_seconds', 'restart'],
    argDefaults: { restart: true },
  },


  'timer_idle_shutdown.cancel': {
    _package: 'timers',
    plugin: 'timer_idle_shutdown',
    method: 'cancel',
  },
  'timer_idle_shutdown.get_state': {
    _package: 'timers',
    plugin: 'timer_idle_shutdown',
    method: 'get_state',
  },
  'timer_idle_shutdown': {
    _package: 'timers',
    plugin: 'timer_idle_shutdown',
    method: 'start',
    argKeys: ['wait_seconds', 'restart'],
    argDefaults: { restart: true },
  },



  // Host
  getAutohotspotStatus: {
    _package: 'host',
    plugin: 'get_autohotspot_status',
  },
  startAutohotspot: {
    _package: 'host',
    plugin: 'start_autohotspot',
  },
  stopAutohotspot: {
    _package: 'host',
    plugin: 'stop_autohotspot',
  },
  getIpAddress: {
    _package: 'host',
    plugin: 'get_ip_address',
  },
  getDiskUsage: {
    _package: 'host',
    plugin: 'get_disk_usage',
  },
  reboot: {
    _package: 'host',
    plugin: 'reboot',
  },
  shutdown: {
    _package: 'host',
    plugin: 'shutdown',
  },
  say_my_ip: {
    _package: 'host',
    plugin: 'say_my_ip',
    argKeys: ['option'],
  },

  // Misc
  getAppSettings: {
    _package: 'misc',
    plugin: 'get_app_settings'
  },

  setAppSettings: {
    _package: 'misc',
    plugin: 'set_app_settings',
    argKeys: ['settings'],
  },

  getBoxSettings: {
    _package: 'misc',
    plugin: 'get_box_settings',
  },

  setBoxSetting: {
    _package: 'misc',
    plugin: 'set_box_setting',
    argKeys: ['key', 'value'],
  },

  getSystemInfo: {
    _package: 'misc',
    plugin: 'get_system_info',
  },

  getLogTail: {
    _package: 'misc',
    plugin: 'get_log_tail',
    argKeys: ['log', 'lines'],
  },

  getDebugLogging: {
    _package: 'misc',
    plugin: 'get_debug_logging',
  },

  setDebugLogging: {
    _package: 'misc',
    plugin: 'set_debug_logging',
    argKeys: ['enabled'],
  },

  getThrottled: {
    _package: 'host',
    plugin: 'get_throttled',
  },

  getWifiStatus: {
    _package: 'host',
    plugin: 'get_wifi_status',
  },

  scanWifi: {
    _package: 'host',
    plugin: 'scan_wifi',
  },

  addWifi: {
    _package: 'host',
    plugin: 'add_wifi',
    argKeys: ['ssid', 'password', 'hidden'],
  },

  deleteWifi: {
    _package: 'host',
    plugin: 'delete_wifi',
    argKeys: ['uuid'],
  },

  connectWifi: {
    _package: 'host',
    plugin: 'connect_wifi',
    argKeys: ['uuid'],
  },

  restartService: {
    _package: 'host',
    plugin: 'restart_service',
  },

  // Synchronisation
  'sync_rfidcards_all': {
    _package: 'sync_rfidcards',
    plugin: 'ctrl',
    method: 'sync_all'
  },
  'sync_rfidcards_change_on_rfid_scan': {
    _package: 'sync_rfidcards',
    plugin: 'ctrl',
    method: 'sync_change_on_rfid_scan',
    argKeys: ['option']
  },
};

export default commands;
