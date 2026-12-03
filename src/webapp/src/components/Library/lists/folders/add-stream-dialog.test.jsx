import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import {
  createLibraryFolder,
  deleteLibraryEntries,
  uploadLibraryFile,
} from '../../../../utils/library-api';
import { getSpotifyStatus } from '../../../../utils/spotify-api';
import AddStreamDialog, { isSpotifyLink, parseUrls } from './add-stream-dialog';

vi.mock('../../../../utils/library-api', () => ({
  createLibraryFolder: vi.fn(),
  deleteLibraryEntries: vi.fn(),
  translateLibraryError: (t, error) => error.message,
  uploadLibraryFile: vi.fn(),
}));
vi.mock('../../../../utils/spotify-api', () => ({
  getSpotifyStatus: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: key => key }),
}));

beforeEach(() => {
  vi.clearAllMocks();
  createLibraryFolder.mockResolvedValue({ path: 'Radio/Kinderradio' });
  uploadLibraryFile.mockResolvedValue({ path: 'Radio/Kinderradio/livestream.txt' });
  getSpotifyStatus.mockResolvedValue({ enabled: false });
});

const fillIn = async (user, { kind, name, urls }) => {
  if (kind) await user.click(screen.getByRole('radio', { name: `library.folders.streams.${kind}` }));
  await user.type(screen.getByRole('textbox', { name: 'library.folders.streams.name' }), name);
  await user.type(screen.getByRole('textbox', { name: 'library.folders.streams.url' }), urls);
  await user.click(screen.getByRole('button', { name: 'library.folders.streams.create' }));
};

test('creates a folder with livestream.txt like in Version 2', async () => {
  const user = userEvent.setup();
  const onCreated = vi.fn();
  render(<AddStreamDialog folder="Radio" onClose={vi.fn()} onCreated={onCreated} open />);

  await fillIn(user, { name: 'Kinderradio', urls: 'https://example.com/live.mp3' });

  await waitFor(() => expect(onCreated).toHaveBeenCalled());
  expect(createLibraryFolder).toHaveBeenCalledWith('Radio', 'Kinderradio');
  const { folder, file } = uploadLibraryFile.mock.calls[0][0];
  expect(folder).toBe('Radio/Kinderradio');
  expect(file.name).toBe('livestream.txt');
  expect(await file.text()).toBe('https://example.com/live.mp3\n');
});

test('a podcast is stored as podcast.txt', async () => {
  const user = userEvent.setup();
  render(<AddStreamDialog folder="./" onClose={vi.fn()} onCreated={vi.fn()} open />);

  await fillIn(user, { kind: 'podcast', name: 'Kakadu', urls: 'https://example.com/feed.xml' });

  await waitFor(() => expect(uploadLibraryFile).toHaveBeenCalled());
  expect(uploadLibraryFile.mock.calls[0][0].file.name).toBe('podcast.txt');
});

test('rejects addresses that are not web URLs', async () => {
  const user = userEvent.setup();
  render(<AddStreamDialog folder="Radio" onClose={vi.fn()} onCreated={vi.fn()} open />);

  await fillIn(user, { name: 'Broken', urls: 'example.com/live.mp3' });

  expect(await screen.findByText('library.folders.streams.invalid-url')).toBeInTheDocument();
  expect(createLibraryFolder).not.toHaveBeenCalled();
});

test('removes the new folder again if the upload fails', async () => {
  const user = userEvent.setup();
  uploadLibraryFile.mockRejectedValue(new Error('disk full'));
  const onCreated = vi.fn();
  render(<AddStreamDialog folder="Radio" onClose={vi.fn()} onCreated={onCreated} open />);

  await fillIn(user, { name: 'Kinderradio', urls: 'https://example.com/live.mp3' });

  expect(await screen.findByText('disk full')).toBeInTheDocument();
  expect(deleteLibraryEntries).toHaveBeenCalledWith(['Radio/Kinderradio']);
  expect(onCreated).not.toHaveBeenCalled();
});

test('parseUrls accepts one address per line', () => {
  expect(parseUrls(' https://a.example/x \n\nhttps://b.example/y\n')).toEqual([
    'https://a.example/x',
    'https://b.example/y',
  ]);
});

test('offers Spotify folders only when Spotify is enabled', async () => {
  render(<AddStreamDialog folder="./" onClose={vi.fn()} onCreated={vi.fn()} open />);
  await waitFor(() => expect(getSpotifyStatus).toHaveBeenCalled());
  expect(screen.queryByRole('radio', { name: 'library.folders.streams.spotify' })).toBeNull();
});

test('a Spotify link is stored as spotify.txt like in Version 2', async () => {
  getSpotifyStatus.mockResolvedValue({ enabled: true });
  const user = userEvent.setup();
  const onCreated = vi.fn();
  render(<AddStreamDialog folder="./" onClose={vi.fn()} onCreated={onCreated} open />);

  await screen.findByRole('radio', { name: 'library.folders.streams.spotify' });
  await fillIn(user, {
    kind: 'spotify',
    name: 'Bibi',
    urls: 'https://open.spotify.com/album/4aawyAB9vmqN3uQ7FjRGTy?si=x',
  });

  await waitFor(() => expect(onCreated).toHaveBeenCalled());
  const { file } = uploadLibraryFile.mock.calls[0][0];
  expect(file.name).toBe('spotify.txt');
  expect(await file.text()).toBe('https://open.spotify.com/album/4aawyAB9vmqN3uQ7FjRGTy?si=x\n');
});

test('rejects Spotify links of unsupported content', async () => {
  getSpotifyStatus.mockResolvedValue({ enabled: true });
  const user = userEvent.setup();
  render(<AddStreamDialog folder="./" onClose={vi.fn()} onCreated={vi.fn()} open />);

  await screen.findByRole('radio', { name: 'library.folders.streams.spotify' });
  await fillIn(user, { kind: 'spotify', name: 'Show', urls: 'https://open.spotify.com/show/abc' });

  expect(await screen.findByText('library.folders.streams.invalid-spotify')).toBeTruthy();
  expect(createLibraryFolder).not.toHaveBeenCalled();
});

test('recognizes Spotify links and URIs', () => {
  expect(isSpotifyLink('spotify:playlist:37i9dQZF1DX0XUsuxWHRQd')).toBe(true);
  expect(isSpotifyLink('https://open.spotify.com/intl-de/artist/0OdUWJ0sBjDrqHygGUXeCF')).toBe(true);
  expect(isSpotifyLink('https://open.spotify.com/episode/abc')).toBe(false);
  expect(isSpotifyLink('https://example.com/album/abc')).toBe(false);
});
