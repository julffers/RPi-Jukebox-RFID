import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import {
  createLibraryFolder,
  deleteLibraryEntries,
  uploadLibraryFile,
} from '../../../../utils/library-api';
import AddStreamDialog, { parseUrls } from './add-stream-dialog';

vi.mock('../../../../utils/library-api', () => ({
  createLibraryFolder: vi.fn(),
  deleteLibraryEntries: vi.fn(),
  translateLibraryError: (t, error) => error.message,
  uploadLibraryFile: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: key => key }),
}));

beforeEach(() => {
  vi.clearAllMocks();
  createLibraryFolder.mockResolvedValue({ path: 'Radio/Kinderradio' });
  uploadLibraryFile.mockResolvedValue({ path: 'Radio/Kinderradio/livestream.txt' });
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
