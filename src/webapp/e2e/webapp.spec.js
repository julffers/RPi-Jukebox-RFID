import { expect, test } from '@playwright/test';

const rpcResults = {
  get_app_settings: { show_covers: false },
  get_autohotspot_status: 'inactive',
  get_box_settings: {
    values: {
      'pulse.startup_volume': 40,
      'jingle.volume': null,
      'jingle.play_startup_sound': true,
      'jingle.play_shutdown_sound': true,
      'speaking_text.lang': 'de',
      'playermpd.end_of_playlist_next_action': 'none',
      'pulse.toggle_on_connect': true,
      'bluetooth_audio_buttons.enable': true,
      'host.wlan_power.disable_power_down': true,
    },
    restart: [
      'bluetooth_audio_buttons.enable',
      'host.wlan_power.disable_power_down',
      'playermpd.end_of_playlist_next_action',
      'pulse.toggle_on_connect',
    ],
    restart_required: [],
    choices: {
      'playermpd.end_of_playlist_next_action': ['none', 'rewind', 'stop'],
      'speaking_text.lang': ['de', 'en'],
    },
  },
  get_disk_usage: { used: 8_000, total: 32_000 },
  get_folder_content: [
    {
      name: 'Albums',
      relpath: 'Music/Rock/Albums',
      type: 'directory',
    },
    {
      name: 'sample.mp3',
      relpath: 'Music/Rock/sample.mp3',
      type: 'file',
    },
  ],
  get_folder_settings: { resume: true, shuffle: false, loop: false, single: false },
  get_debug_logging: false,
  get_ip_address: '192.168.1.42',
  get_log_tail: {
    file: 'app.log',
    lines: [
      '03.12.2026 09:00:00 - 42:daemon.py - jb.daemon - MainThread - INFO - Starting Jukebox Daemon',
      '03.12.2026 09:00:05 - 99:reader.py - jb.rfid - Thread-1 - INFO - Received card id = 0001234567',
    ],
    log: 'app',
    truncated: false,
  },
  get_system_info: {
    debug_logging: false,
    git: 'abc1234 [2026-12-03] Web App: system page',
    hostname: 'phoniebox',
    jukebox_start: 1_796_000_000,
    kernel: '6.12.34+rpt-rpi-v8',
    load: [0.42, 0.35, 0.3],
    memory: { available: 200_000_000, total: 438_000_000 },
    model: 'Raspberry Pi Zero 2 W Rev 1.0',
    os: 'Debian GNU/Linux 13 (trixie)',
    plugins_failed: {},
    python: '3.13.5',
    uptime_sec: 7_380,
    version: '3.7.0-alpha',
  },
  get_throttled: 'All OK - not throttled',
  get_wifi_status: {
    available: true,
    device: { connection: 'preconfigured', device: 'wlan0', state: 'connected' },
    networks: [
      { active: true, hidden: false, name: 'preconfigured', priority: 0, ssid: 'Zuhause', uuid: 'u1' },
    ],
  },
  scan_wifi: [
    { in_use: true, secure: true, signal: 72, ssid: 'Zuhause' },
    { in_use: false, secure: true, signal: 55, ssid: 'Ferienhaus' },
  ],
  get_second_swipe_action: 'toggle',
  get_outputs: {
    active_sink: 'speaker',
    sink_list: [
      { alias: 'Built-in speaker', pulse_sink_name: 'speaker' },
      { alias: 'USB audio', pulse_sink_name: 'usb' },
    ],
  },
  get_soft_max_volume: 80,
  get_state: {
    enabled: false,
    remaining_seconds: 0,
    running: false,
  },
  get_volume: 42,
  get_single_coverart: 'test-cover.png',
  list_albums: [
    { albumartist: 'Daft Punk', album: ['Discovery', 'Random Access Memories'] },
    { albumartist: 'Massive Attack', album: 'Mezzanine' },
  ],
  list_songs_by_artist_and_album: [
    {
      album: 'Bedtime Stories',
      artist: 'Storyteller',
      duration: 180,
      file: 'service:track:chapter-one',
      provider: 'streaming',
      title: 'Chapter One',
      track: '1',
    },
  ],
  list_cards: {
    '0001234567': {
      action: { args: [] },
      from_alias: '',
      func: 'play',
    },
  },
};

const socketEvents = {
  'batt_status': { charging: false, soc: 76 },
  'core.plugins.loaded': { battmon: true },
  'core.version': '3.7.0-alpha',
  'host.temperature.cpu': '47.2',
  'host.timer.cputemp': { enabled: true },
  'playerstatus': {
    album: 'Discovery',
    artist: 'Daft Punk',
    duration: '224',
    elapsed: '42',
    file: 'Daft Punk/Discovery/One More Time.mp3',
    random: '0',
    repeat: '0',
    single: '0',
    songid: '1',
    state: 'play',
    title: 'One More Time',
  },
  'volume.level': { mute: false, volume: 42 },
};

async function mockBackend(
  page,
  {
    failRpc = false,
    failMethods = [],
    offline = false,
    rpcGate,
    showCovers = false,
    streamingLibrary = false,
    spotifyConnected = true,
    spotifyLibrary = false,
    authPassword = null,
    timerEvents = {},
  } = {},
) {
  const eventSockets = new Set();
  const libraryCalls = [];
  const rpcCalls = [];
  let spotifyLibraryState = { mode: 'account', items: [] };
  const subscribedTopics = new Set();

  await page.addInitScript(() => {
    window.localStorage.setItem('i18nextLng', 'en');
  });

  await page.route('**/api/v1/library/entries**', async route => {
    const requestUrl = new URL(route.request().url());
    libraryCalls.push(requestUrl.searchParams.get('folder'));
    await route.fulfill({
      body: JSON.stringify({
        entries: rpcResults.get_folder_content,
      }),
      contentType: 'application/json',
      status: 200,
    });
  });

  // Access protection: a session cookie after login with authPassword
  let loggedIn = false;
  await page.route('**/api/v1/auth**', async route => {
    const url = new URL(route.request().url());
    const enabled = authPassword !== null;
    if (url.pathname === '/api/v1/auth/login') {
      const { password } = route.request().postDataJSON();
      if (password !== authPassword) {
        await route.fulfill({
          body: JSON.stringify({ error: { code: 'http_error', message: 'Wrong password.' } }),
          contentType: 'application/json',
          status: 401,
        });
        return;
      }
      loggedIn = true;
    }
    await route.fulfill({
      body: JSON.stringify({ enabled, authenticated: !enabled || loggedIn }),
      contentType: 'application/json',
      status: 200,
    });
  });

  await page.route('**/api/v1/spotify', route => route.fulfill({
    body: JSON.stringify({
      configured: true,
      connected: spotifyConnected,
      device_name: 'Phoniebox',
      enabled: true,
      redirect_uri: 'https://box.example/api/v1/spotify/oauth/callback',
    }),
    contentType: 'application/json',
    status: 200,
  }));

  await page.route('**/api/v1/spotify/oauth/start', route => {
    const origin = new URL(route.request().url()).origin;
    return route.fulfill({
      body: JSON.stringify({
        authorization_url: `${origin}/logo192.png#spotify-authorize`,
      }),
      contentType: 'application/json',
      status: 200,
    });
  });

  await page.route('**/api/v1/spotify/library', async route => {
    const request = route.request();
    if (request.method() === 'PUT') {
      spotifyLibraryState = {
        ...spotifyLibraryState,
        mode: request.postDataJSON().mode,
      };
    }
    await route.fulfill({
      body: JSON.stringify(spotifyLibraryState),
      contentType: 'application/json',
      status: 200,
    });
  });

  await page.route('**/api/v1/spotify/library/items', async route => {
    const request = route.request();
    if (request.method() === 'POST') {
      const item = {
        album: 'Quiet Time',
        albumartist: 'Family',
        content_type: 'playlist',
        content_uri: 'spotify:playlist:quiet-time',
        cover_url: null,
        provider: 'spotify',
      };
      spotifyLibraryState = {
        ...spotifyLibraryState,
        items: [...spotifyLibraryState.items, item],
      };
      await route.fulfill({
        body: JSON.stringify({ item }),
        contentType: 'application/json',
        status: 201,
      });
      return;
    }
    const { uri, uris } = request.postDataJSON();
    const removedUris = new Set(uris || [uri]);
    spotifyLibraryState = {
      ...spotifyLibraryState,
      items: spotifyLibraryState.items.filter(
        item => !removedUris.has(item.content_uri),
      ),
    };
    await route.fulfill({
      body: JSON.stringify(spotifyLibraryState),
      contentType: 'application/json',
      status: 200,
    });
  });

  await page.route('**/api/v1/rpc', async route => {
    const request = route.request();
    const payload = request.postDataJSON();
    rpcCalls.push(payload);

    if (rpcGate) {
      await rpcGate;
    }

    if (failRpc) {
      await route.fulfill({
        body: JSON.stringify({ error: 'Backend unavailable' }),
        contentType: 'application/json',
        status: 503,
      });
      return;
    }

    const key = payload.method || payload.plugin;
    if (failMethods.includes(key)) {
      await route.fulfill({
        body: JSON.stringify({
          id: payload.id,
          error: { message: `${key} went wrong` },
        }),
        contentType: 'application/json',
        status: 200,
      });
      return;
    }
    let result = rpcResults[key] ?? null;
    if (key === 'get_app_settings') {
      result = { show_covers: showCovers };
    }
    if (
      key === 'list_songs_by_artist_and_album' &&
      payload.kwargs.provider === 'spotify'
    ) {
      result = rpcResults.list_songs_by_artist_and_album.map(song => ({
        ...song,
        file: 'spotify:track:chapter-one',
        provider: 'spotify',
      }));
    }
    if (key === 'list_library_sources') {
      result = [
        {
          id: 'mpd',
          label: 'Local',
          views: [
            {
              id: 'albums',
              label: 'Albums',
              kind: 'items',
              content_types: ['album'],
            },
            {
              id: 'folders',
              label: 'Folders',
              kind: 'folders',
              content_types: [],
            },
          ],
        },
        ...(streamingLibrary ? [{
          id: 'streaming',
          label: 'Streaming',
          views: [
            {
              id: 'playlists',
              label: 'Playlists',
              kind: 'items',
              content_types: ['playlist'],
            },
          ],
        }] : []),
        {
          id: 'spotify',
          label: 'Spotify',
          views: [
            {
              id: 'albums',
              label: 'Albums',
              kind: 'items',
              content_types: ['album'],
            },
            {
              id: 'playlists',
              label: 'Playlists',
              kind: 'items',
              content_types: ['playlist'],
            },
            {
              id: 'tracks',
              label: 'Tracks',
              kind: 'items',
              content_types: ['track', 'collection'],
            },
          ],
        },
      ];
    }
    if (key === 'list_library_items') {
      const localItems = rpcResults.list_albums.flatMap(entry => (
        (Array.isArray(entry.album) ? entry.album : [entry.album]).map(album => ({
          ...entry,
          album,
          content_type: 'album',
          provider: 'mpd',
        }))
      ));
      const streamingItems = streamingLibrary ? [{
        albumartist: 'Family',
        album: 'Bedtime Stories',
        content_type: 'playlist',
        content_uri: 'service:playlist:bedtime',
        provider: 'streaming',
      }] : [];
      const spotifyItems = spotifyLibraryState.mode === 'curated'
        ? spotifyLibraryState.items
        : (spotifyLibrary ? [{
          albumartist: 'Family',
          album: 'Bedtime Stories',
          content_type: 'playlist',
          content_uri: 'spotify:playlist:bedtime',
          provider: 'spotify',
        }] : []);
      result = [...localItems, ...streamingItems, ...spotifyItems].filter(item => (
        (!payload.kwargs.provider || item.provider === payload.kwargs.provider) &&
        (
          !payload.kwargs.content_types ||
          payload.kwargs.content_types.includes(item.content_type)
        )
      ));
    }
    await route.fulfill({
      body: JSON.stringify({
        id: payload.id,
        result,
      }),
      contentType: 'application/json',
      status: 200,
    });
  });

  await page.route('**/cover-cache/test-cover.png', route => route.fulfill({
    contentType: 'image/png',
    path: 'public/logo192.png',
    status: 200,
  }));

  await page.routeWebSocket('**/api/v1/events', socket => {
    if (offline) {
      socket.close();
      return;
    }
    eventSockets.add(socket);
    socket.onMessage(message => {
      const payload = JSON.parse(message);
      if (payload.type !== 'subscribe') {
        return;
      }

      payload.topics.forEach(topic => {
        subscribedTopics.add(topic);
        const events = { ...socketEvents, ...timerEvents };
        if (topic in events) {
          socket.send(JSON.stringify({
            type: 'event',
            topic,
            data: events[topic],
          }));
        }
      });
    });
  });

  const publishEvent = (topic, data) => {
    eventSockets.forEach(socket => {
      socket.send(JSON.stringify({
        type: 'event',
        topic,
        data,
      }));
    });
  };

  return {
    libraryCalls,
    publishEvent,
    rpcCalls,
    subscribedTopics,
  };
}

async function expectStableLayout(page) {
  await expect(page.locator('#root')).not.toBeEmpty();
  await expect(page.locator('.MuiBottomNavigation-root')).toBeVisible();

  const layout = await page.evaluate(() => {
    const actions = Array.from(
      document.querySelectorAll('.MuiBottomNavigationAction-root'),
      element => element.getBoundingClientRect(),
    );
    const nav = document.querySelector('.MuiBottomNavigation-root')
      .getBoundingClientRect();
    const actionRows = Array.from(document.querySelectorAll('.MuiListItem-root'));

    return {
      horizontalOverflow: document.documentElement.scrollWidth > window.innerWidth,
      navWithinViewport: nav.top >= 0 && nav.bottom <= window.innerHeight + 1,
      overlappingContentActions: actionRows.some(row => {
        const text = row.querySelector('.MuiListItemText-root');
        const action = row.querySelector(
          '.MuiButton-root, .MuiIconButton-root, .MuiSwitch-root',
        );
        if (!text || !action) {
          return false;
        }

        const textRect = text.getBoundingClientRect();
        const actionRect = action.getBoundingClientRect();
        return (
          textRect.left < actionRect.right &&
          textRect.right > actionRect.left &&
          textRect.top < actionRect.bottom &&
          textRect.bottom > actionRect.top
        );
      }),
      overlappingActions: actions.some((action, index) => (
        actions.slice(index + 1).some(other => (
          action.left < other.right &&
          action.right > other.left &&
          action.top < other.bottom &&
          action.bottom > other.top
        ))
      )),
    };
  });

  expect(layout).toEqual({
    horizontalOverflow: false,
    navWithinViewport: true,
    overlappingContentActions: false,
    overlappingActions: false,
  });
}

async function expectAbove(top, bottom) {
  const [topBox, bottomBox] = await Promise.all([
    top.boundingBox(),
    bottom.boundingBox(),
  ]);

  expect(topBox.y + topBox.height).toBeLessThanOrEqual(bottomBox.y);
}

function collectConsoleErrors(page) {
  const errors = [];
  page.on('console', message => {
    if (message.type() === 'error') {
      errors.push(message.text());
    }
  });
  return errors;
}

const routes = [
  {
    name: 'player',
    path: '/',
    ready: '#player',
    text: 'One More Time',
  },
  {
    name: 'library',
    path: '/#/library',
    ready: '#library',
    text: 'Discovery',
  },
  {
    name: 'cards',
    path: '/#/cards',
    ready: '#cards',
    text: '0001234567',
  },
  {
    name: 'settings',
    path: '/#/settings',
    ready: '#settings',
    text: '192.168.1.42',
  },
];

for (const route of routes) {
  test(`${route.name} route renders`, async ({ page }) => {
    const consoleErrors = collectConsoleErrors(page);
    await mockBackend(page);
    await page.goto(route.path);
    await expect(page.locator(route.ready)).toBeVisible();
    await expect(page.getByText(route.text, { exact: false }).first()).toBeVisible();
    await expectStableLayout(page);
    if (route.name === 'library') {
      await expectAbove(
        page.getByRole('tab', { name: 'Overview' }),
        page.getByText('Discovery', { exact: true }),
      );
    }
    if (route.name === 'cards') {
      await expectAbove(
        page.getByRole('heading', { name: 'Cards' }),
        page.getByText('0001234567', { exact: true }),
      );
    }
    await expect(page).toHaveScreenshot(`${route.name}.png`);
    expect(consoleErrors).toEqual([]);
  });
}

test('bottom navigation changes routes', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  await mockBackend(page);
  await page.goto('/');

  await page.getByRole('link', { name: 'Library' }).click();
  await expect(page).toHaveURL(/#\/library\/overview$/);

  await page.getByRole('link', { name: 'Cards' }).click();
  await expect(page).toHaveURL(/#\/cards$/);

  await page.getByRole('link', { name: 'Settings' }).click();
  await expect(page).toHaveURL(/#\/settings$/);
  expect(consoleErrors).toEqual([]);
});

test('player backdrop covers its full width across the md breakpoint', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'desktop');
  const consoleErrors = collectConsoleErrors(page);
  await page.setViewportSize({ width: 800, height: 800 });
  await mockBackend(page, { showCovers: true });
  await page.goto('/');

  await expect(page.locator('#player img')).toBeVisible();
  for (const width of [800, 899, 900]) {
    await page.setViewportSize({ width, height: 800 });
    const [playerBox, backdropBox] = await Promise.all([
      page.locator('#player').boundingBox(),
      page.getByTestId('player-backdrop').boundingBox(),
    ]);

    expect(backdropBox.x).toBeCloseTo(playerBox.x, 0);
    expect(backdropBox.width).toBeCloseTo(playerBox.width, 0);
    expect(playerBox.width).toBeCloseTo(width < 900 ? width : width / 2, 0);
  }

  await page.setViewportSize({ width: 899, height: 800 });
  await expect(page).toHaveScreenshot('player-899.png');
  expect(consoleErrors).toEqual([]);
});

test('encoded library folder routes preserve the folder path', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  const { libraryCalls } = await mockBackend(page);
  await page.goto('/#/library/folders/Music%2FRock');

  await expect.poll(() => libraryCalls).toContain('Music/Rock');
  await expect(page).toHaveURL(/#\/library\/mpd\/folders\/Music%2FRock$/);
  await expect(page.getByRole('link', { name: 'Library' })).toHaveClass(/Mui-selected/);
  await expect(page.getByText('sample.mp3')).toBeVisible();
  await expectStableLayout(page);
  expect(consoleErrors).toEqual([]);
});

test('local library tabs replace the current nested route', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  await mockBackend(page);
  await page.goto('/#/library/mpd/folders/Music%2FRock?cardId=123');

  await page.getByRole('tab', { name: 'Albums' }).click();

  await expect(page).toHaveURL(/#\/library\/mpd\/albums\?cardId=123$/);
  await expect(page.getByText('Discovery', { exact: true })).toBeVisible();
  expect(consoleErrors).toEqual([]);
});

test('library playback preserves provider and content URI', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  const { rpcCalls } = await mockBackend(page, { streamingLibrary: true });
  await page.goto('/#/library');

  await expect(
    page.getByRole('heading', { name: 'Streaming Playlists' }),
  ).toBeVisible();
  await page.getByRole('tab', { name: 'Streaming' }).click();
  await expect(page).toHaveURL(/#\/library\/streaming\/playlists$/);

  await page.getByText('Bedtime Stories', { exact: true }).click();
  await expect(page.getByText('Chapter One', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Play' }).click();

  await expect.poll(() => (
    rpcCalls.find(call => call.method === 'play_album')?.kwargs
  )).toEqual({
    album: 'Bedtime Stories',
    albumartist: 'Family',
    content_uri: 'service:playlist:bedtime',
    provider: 'streaming',
  });
  expect(consoleErrors).toEqual([]);
});

test('Spotify library playback preserves provider and content URI', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  const { rpcCalls } = await mockBackend(page, { spotifyLibrary: true });
  await page.goto('/#/library/spotify/playlists');

  await page.getByText('Bedtime Stories', { exact: true }).click();
  await expect(page.getByText('Chapter One', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Play' }).click();

  await expect.poll(() => (
    rpcCalls.find(call => call.method === 'play_album')?.kwargs
  )).toEqual({
    album: 'Bedtime Stories',
    albumartist: 'Family',
    content_uri: 'spotify:playlist:bedtime',
    provider: 'spotify',
  });
  expect(consoleErrors).toEqual([]);
});

test('Spotify account and device status render in settings', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  await mockBackend(page);
  await page.goto('/#/settings');

  const spotifyTitle = page.getByText('Spotify', { exact: true });
  await spotifyTitle.scrollIntoViewIfNeeded();
  await expect(spotifyTitle).toBeVisible();
  const spotifyCard = page.locator('.MuiCard-root').filter({ has: spotifyTitle });
  await expect(spotifyCard.getByText('Connected', { exact: true })).toBeVisible();
  await expect(spotifyCard.getByText('Phoniebox', { exact: true })).toBeVisible();
  await expect(spotifyCard.getByRole('button', { name: 'Disconnect' })).toBeVisible();
  await expectStableLayout(page);
  expect(consoleErrors).toEqual([]);
});

test('Spotify library manages curated shared links', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  await mockBackend(page);
  await page.goto('/#/settings');

  const curated = page.getByRole('button', { name: 'Curated library' });
  await curated.scrollIntoViewIfNeeded();
  await curated.click();

  await page.getByRole('link', { name: 'Library' }).click();
  await page.getByRole('tab', { name: 'Spotify' }).click();
  await page.getByRole('button', { name: 'Add link' }).click();
  await page.getByLabel('Spotify link').fill(
    'https://open.spotify.com/playlist/4LyGZmj7LKOUECh4ZlNCML',
  );
  await page.getByRole('button', { name: 'Add', exact: true }).click();

  await expect(page).toHaveURL(/#\/library\/spotify\/playlists$/);
  await expect(page.getByText('Quiet Time', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Select', exact: true }).click();
  await page.getByRole('checkbox', { name: 'Select Quiet Time' }).click();
  await page.getByRole('button', { name: 'Remove 1 item' }).click();
  await page.getByRole('button', { name: 'Delete', exact: true }).click();
  await expect(page.getByText('Your library is empty!')).toBeVisible();
  expect(consoleErrors).toEqual([]);
});

test('Spotify authorization opens before fetching the redirect URL', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  await mockBackend(page, { spotifyConnected: false });
  await page.goto('/#/settings');

  const popupPromise = page.waitForEvent('popup');
  await page.getByRole('button', { name: 'Connect' }).click();
  const popup = await popupPromise;

  await expect(popup).toHaveURL(/logo192\.png#spotify-authorize$/);
  await popup.close();
  expect(consoleErrors).toEqual([]);
});

test('cards route shows its loading state while RPC is pending', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  let releaseRpc;
  const rpcGate = new Promise(resolve => {
    releaseRpc = resolve;
  });

  await mockBackend(page, { rpcGate });
  await page.goto('/#/cards');

  await expect(page.getByRole('progressbar')).toBeVisible();
  releaseRpc();
  await expect(page.getByText('0001234567')).toBeVisible();
  expect(consoleErrors).toEqual([]);
});

test('RPC failures leave navigation and an error state available', async ({ page }) => {
  await mockBackend(page, { failRpc: true });
  await page.goto('/#/cards');

  await expect(page.getByText('An error occurred while loading cards list.')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Settings' })).toBeVisible();
  await expectStableLayout(page);
});

test('an unreachable Phoniebox is shown app-wide', async ({ page }) => {
  await mockBackend(page, { offline: true });
  await page.goto('/');

  await expect(page.getByRole('status')).toContainText('No connection to the Phoniebox');
  await expect(page.getByRole('link', { name: 'Settings' })).toBeVisible();
});

test('a failed action shows its error', async ({ page }) => {
  await mockBackend(page, { failMethods: ['play_folder'] });
  await page.goto('/#/library/folders/Music%2FRock');

  await page.getByRole('button', { name: 'Albums' }).click();

  await expect(page.getByText('Action failed: play_folder went wrong')).toBeVisible();
});

test('timer settings follow authoritative backend state', async ({ page }) => {
  const timerTopic = 'timers.timer_shutdown';
  const {
    publishEvent,
    rpcCalls,
    subscribedTopics,
  } = await mockBackend(page);
  await page.goto('/#/settings');

  const shutdownTimer = page.getByRole('listitem').filter({
    has: page.getByText('Shut Down', { exact: true }),
  });
  await expect.poll(() => Array.from(subscribedTopics)).toContain(timerTopic);
  publishEvent(timerTopic, {
    enabled: true,
    remaining_seconds: 3600,
  });
  await expect(page.getByText('1:00:00')).toBeVisible();
  await shutdownTimer.getByRole('button', { name: 'Cancel' }).click();
  await expect(
    shutdownTimer.getByRole('button', { name: 'Set timer' }),
  ).toBeVisible();
  await expect.poll(() => (
    rpcCalls.filter(call => (
      call.plugin === 'timer_shutdown' && call.method === 'cancel'
    )).length
  )).toBe(1);

  publishEvent(timerTopic, {
    enabled: true,
    remaining_seconds: 7200,
  });
  await expect(page.getByText('2:00:00')).toBeVisible();

  publishEvent(timerTopic, {
    enabled: false,
    remaining_seconds: 0,
  });
  const setTimer = shutdownTimer.getByRole('button', { name: 'Set timer' });
  await expect(setTimer).toBeVisible();
  await setTimer.click();
  const slider = page.getByRole('slider');
  await slider.press('ArrowRight');
  await slider.press('ArrowRight');
  await page.getByRole('button', { name: 'Start timer' }).click();

  await expect.poll(() => (
    rpcCalls.filter(call => (
      call.plugin === 'timer_shutdown' && call.method === 'start'
    ))
  )).toHaveLength(1);
  const [startCall] = rpcCalls.filter(call => (
    call.plugin === 'timer_shutdown' && call.method === 'start'
  ));
  expect(startCall.kwargs).toEqual({ wait_seconds: 300 });
  expect(rpcCalls.filter(call => (
    call.plugin === 'timer_shutdown' && call.method === 'cancel'
  ))).toHaveLength(1);
});

test('folder playback options are saved for the open folder', async ({ page }) => {
  const { rpcCalls } = await mockBackend(page);
  await page.goto('/#/library/folders/Music%2FRock');

  await page.getByRole('button', { name: 'Playback options' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('switch', { name: 'Resume' })).toBeChecked();
  await dialog.getByRole('switch', { name: 'Shuffle' }).click();

  await expect.poll(() => rpcCalls.find(call => call.method === 'set_folder_settings')?.kwargs)
    .toEqual({ folder: 'Music/Rock', shuffle: true });
});

test('second swipe action can be changed in the settings', async ({ page }) => {
  const { rpcCalls } = await mockBackend(page);
  await page.goto('/#/settings');

  const ignore = page.getByRole('radio', { name: 'Ignore the card' });
  await expect(page.getByRole('radio', { name: 'Toggle pause / play' })).toBeChecked();
  await ignore.click();

  await expect.poll(() => rpcCalls.find(call => call.method === 'set_second_swipe_action')?.kwargs)
    .toEqual({ action: 'nothing' });
});


test('a card can be registered by typing its ID, with per-card options', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  const { rpcCalls } = await mockBackend(page);
  await page.goto('/#/cards/register');

  await page.getByLabel('Card ID').fill('0001234567');
  await page.getByRole('button', { name: 'Apply' }).click();

  await expect(page.getByText('This card is already registered (play)')).toBeVisible();
  await page.getByRole('combobox', { name: 'Actions' }).selectOption('host');
  await page.locator('select[name="commands"]').selectOption('reboot');
  await page.getByRole('switch', { name: 'Repeat immediately' }).click();
  await page.getByRole('button', { name: 'Save' }).click();

  await expect(page).toHaveURL(/#\/cards\/?$/);
  await expect.poll(() => rpcCalls.find(call => call.plugin === 'register_card')?.kwargs)
    .toEqual({
      card_id: '0001234567',
      cmd_alias: 'reboot',
      overwrite: true,
      ignore_same_id_delay: true,
    });
  expect(consoleErrors).toEqual([]);
});

test('editing a card shows its stored options', async ({ page }) => {
  await mockBackend(page);
  await page.route('**/api/v1/rpc', async (route, request) => {
    if (request.postDataJSON().plugin !== 'list_cards') return route.fallback();
    await route.fulfill({
      body: JSON.stringify({
        id: request.postDataJSON().id,
        result: {
          '0001234567': {
            action: { args: [] },
            from_alias: 'reboot',
            func: 'reboot',
            ignore_card_removal_action: true,
          },
        },
      }),
      contentType: 'application/json',
    });
  });
  await page.goto('/#/cards/0001234567/edit');

  await expect(page.getByRole('switch', { name: 'Do nothing on removal' })).toBeChecked();
  await expect(page.getByRole('switch', { name: 'Repeat immediately' })).not.toBeChecked();
});

test('more settings are saved and offer a restart when needed', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  const { rpcCalls } = await mockBackend(page);
  await page.route('**/api/v1/rpc', async (route, request) => {
    const payload = request.postDataJSON();
    if (payload.plugin !== 'set_box_setting') return route.fallback();
    rpcCalls.push(payload);
    await route.fulfill({
      body: JSON.stringify({
        id: payload.id,
        result: { ...payload.kwargs, restart_required: true },
      }),
      contentType: 'application/json',
    });
  });
  await page.goto('/#/settings');

  const wlan = page.getByRole('switch', { name: 'Turn off WiFi power saving' });
  await expect(wlan).toBeChecked();
  await wlan.click();

  await expect.poll(() => rpcCalls.find(call => call.plugin === 'set_box_setting')?.kwargs)
    .toEqual({ key: 'host.wlan_power.disable_power_down', value: false });
  await expect(wlan).not.toBeChecked();
  await expect(page.getByText('Some changes take effect after restarting the Jukebox.')).toBeVisible();
  await page.getByRole('button', { name: 'Restart now' }).click();
  await expect.poll(() => rpcCalls.some(call => call.plugin === 'restart_service')).toBe(true);
  await expect(page.getByText('The Jukebox is restarting …')).toBeVisible();
  expect(consoleErrors).toEqual([]);
});

test('the system page shows info and the log and switches debug logging', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  const { rpcCalls } = await mockBackend(page);
  await page.goto('/#/settings');

  await page.getByRole('link', { name: 'System info and log' }).click();
  await expect(page).toHaveURL(/#\/settings\/system$/);
  await expect(page.getByText('Raspberry Pi Zero 2 W Rev 1.0')).toBeVisible();
  await expect(page.getByText('2 h 3 min')).toBeVisible();
  await expect(page.getByRole('log')).toContainText('Received card id = 0001234567');

  await page.getByRole('switch', { name: 'Record debug messages' }).click();
  await expect.poll(() => rpcCalls.find(call => call.plugin === 'set_debug_logging')?.kwargs)
    .toEqual({ enabled: true });

  await page.getByRole('button', { name: 'Errors' }).click();
  await expect.poll(() => rpcCalls.filter(call => call.plugin === 'get_log_tail').map(call => call.kwargs.log))
    .toContain('errors');

  await page.getByRole('link', { name: 'Back' }).click();
  await expect(page).toHaveURL(/#\/settings$/);
  expect(consoleErrors).toEqual([]);
});

test('a WiFi network is saved from the networks in range', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  const { rpcCalls } = await mockBackend(page);
  await page.goto('/#/settings');

  await expect(page.getByRole('list', { name: 'Saved WiFi networks' })).toContainText('Zuhause');
  await page.getByRole('button', { name: 'Add WiFi' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByText('Ferienhaus').click();
  await dialog.getByRole('textbox', { name: 'Password' }).fill('urlaub2026');
  await dialog.getByRole('button', { name: 'Save' }).click();

  await expect.poll(() => rpcCalls.find(call => call.plugin === 'add_wifi')?.kwargs)
    .toEqual({ ssid: 'Ferienhaus', password: 'urlaub2026', hidden: false });
  await expect(page.getByText('WiFi “Ferienhaus” saved.')).toBeVisible();
  expect(consoleErrors).toEqual([]);
});

test('a protected Phoniebox asks for the password first', async ({ page }) => {
  const consoleErrors = collectConsoleErrors(page);
  const { rpcCalls } = await mockBackend(page, { authPassword: 'geheim' });
  await page.goto('/');

  const password = page.getByLabel('Password');
  await expect(password).toBeVisible();
  await expect(page.locator('.MuiBottomNavigation-root')).toHaveCount(0);
  expect(rpcCalls).toEqual([]);

  await password.fill('falsch');
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.getByText('The password is wrong.')).toBeVisible();

  await page.getByLabel('Password').fill('geheim');
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.locator('.MuiBottomNavigation-root')).toBeVisible();
  expect(consoleErrors.filter(error => !error.includes('401'))).toEqual([]);
});
