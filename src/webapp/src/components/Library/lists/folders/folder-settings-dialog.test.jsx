import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../../../utils/request';
import FolderSettingsDialog from './folder-settings-dialog';

vi.mock('../../../../utils/request', () => ({
  default: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: key => key }),
}));

const allOff = { resume: false, shuffle: false, loop: false, single: false };

beforeEach(() => {
  request.mockReset();
});

test('loads the options of the folder and saves a changed option', async () => {
  request.mockImplementation(async (command, kwargs) => {
    if (command === 'getFolderSettings') return { result: allOff };
    return { result: { ...allOff, resume: kwargs.resume } };
  });
  render(<FolderSettingsDialog folder="Kids/Stories" onClose={vi.fn()} open />);

  const resume = await screen.findByRole('switch', { name: 'library.folders.settings.resume' });
  expect(request).toHaveBeenCalledWith('getFolderSettings', { folder: 'Kids/Stories' });
  expect(resume).not.toBeChecked();

  await userEvent.setup().click(resume);

  expect(request).toHaveBeenCalledWith('setFolderSettings', { folder: 'Kids/Stories', resume: true });
  await waitFor(() => expect(resume).toBeChecked());
});

test('shows an error if the options cannot be loaded', async () => {
  request.mockResolvedValue({ error: new Error('offline') });
  render(<FolderSettingsDialog folder="Kids/Stories" onClose={vi.fn()} open />);

  expect(await screen.findByText('library.folders.settings.error')).toBeInTheDocument();
  expect(screen.queryByRole('switch')).not.toBeInTheDocument();
});

test('does not load anything while closed', () => {
  render(<FolderSettingsDialog folder="Kids/Stories" onClose={vi.fn()} open={false} />);

  expect(request).not.toHaveBeenCalled();
});
