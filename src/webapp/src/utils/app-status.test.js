import { beforeEach, expect, test, vi } from 'vitest';

import {
  clearError,
  getAppStatus,
  isReadCommand,
  reportConnection,
  reportError,
  resetAppStatus,
  subscribeAppStatus,
} from './app-status';

beforeEach(() => resetAppStatus());

test('failed actions are reported, failed reads are not', () => {
  reportError('getVolume', 'timeout');
  reportError('cardsList', 'timeout');
  expect(getAppStatus().error).toBeNull();

  reportError('play_folder', 'Spotify Connect device is not available');
  expect(getAppStatus().error).toMatchObject({
    command: 'play_folder',
    message: 'Spotify Connect device is not available',
  });

  clearError();
  expect(getAppStatus().error).toBeNull();
});

test('every failure gets a new id, so a repeated error shows again', () => {
  reportError('next_song', new Error('boom'));
  const first = getAppStatus().error.id;
  reportError('next_song', new Error('boom'));
  expect(getAppStatus().error.id).not.toBe(first);
  expect(getAppStatus().error.message).toBe('boom');
});

test('connection changes notify listeners once', () => {
  const listener = vi.fn();
  const unsubscribe = subscribeAppStatus(listener);
  reportConnection(true);
  reportConnection(true);
  reportConnection(false);
  unsubscribe();
  reportConnection(true);
  expect(listener.mock.calls.map(([state]) => state.connection)).toEqual(['online', 'offline']);
});

test('read commands', () => {
  ['getAlbumCoverArt', 'libraryItems', 'folderList', 'cardsList', 'playerstatus', 'songList']
    .forEach((command) => expect(isReadCommand(command)).toBe(true));
  ['play', 'setVolume', 'registerCard', 'shutdown', 'toggle_output']
    .forEach((command) => expect(isReadCommand(command)).toBe(false));
});
