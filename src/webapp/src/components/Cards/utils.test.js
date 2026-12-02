import { expect, test } from 'vitest';

import commands from '../../commands';
import {
  buildActionData,
  findActionByCommand,
  getArgsValues,
} from './utils';


test('timer commands map and default the restart argument', () => {
  for (const command of [
    'timer_fade_volume',
    'timer_idle_shutdown',
    'timer_shutdown',
    'timer_stop_player',
  ]) {
    expect(commands[command].argKeys).toEqual(['wait_seconds', 'restart']);
  }

  const legacy = buildActionData(
    'timers',
    'timer_shutdown',
    [300],
  );
  expect(getArgsValues(legacy)).toEqual([300, true]);

  const explicit = buildActionData(
    'timers',
    'timer_shutdown',
    [300, false],
  );
  expect(getArgsValues(explicit)).toEqual([300, false]);
});

test('player card contracts preserve provider-qualified content', () => {
  expect(commands.play_single.argKeys).toEqual(['song_url', 'provider']);
  expect(commands.play_album.argKeys).toEqual([
    'albumartist',
    'album',
    'content_uri',
    'provider',
  ]);

  const providerAlbum = buildActionData('play_music', 'play_album', {
    albumartist: 'Artist',
    album: 'Album',
    content_uri: 'service:album:123',
    provider: 'streaming',
  });
  expect(getArgsValues(providerAlbum)).toEqual([
    'Artist',
    'Album',
    'service:album:123',
    'streaming',
  ]);

  const legacyAlbum = buildActionData(
    'play_music',
    'play_album',
    ['Artist', 'Album'],
  );
  expect(getArgsValues(legacyAlbum)).toEqual([
    'Artist',
    'Album',
    undefined,
    undefined,
  ]);
});

test('folder cards keep the recursive flag and default it to true', () => {
  for (const command of ['play_card', 'play_folder']) {
    expect(commands[command].argKeys).toEqual(['folder', 'recursive']);

    const legacy = buildActionData('play_music', command, ['Stories']);
    expect(getArgsValues(legacy)).toEqual(['Stories', true]);

    const fromLibrary = buildActionData('play_music', command, {
      folder: 'Stories',
      recursive: true,
    });
    expect(getArgsValues(fromLibrary)).toEqual(['Stories', true]);

    const flat = buildActionData('play_music', command, ['Stories', false]);
    expect(getArgsValues(flat)).toEqual(['Stories', false]);
  }
});

test('play_card cards are found as music cards', () => {
  expect(findActionByCommand('play_card')).toBe('play_music');
  expect(findActionByCommand('no_such_alias')).toBeUndefined();
});
