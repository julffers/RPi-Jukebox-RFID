import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { expect, test, vi } from 'vitest';

import request from '../../../../utils/request';
import FolderListItem from './folder-list-item';

vi.mock('../../../../utils/request', () => ({
  default: vi.fn().mockResolvedValue({ result: null }),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: key => key }),
}));

const folder = { type: 'directory', name: 'Stories', relpath: 'Kids/Stories' };

const renderItem = (props) => render(
  <MemoryRouter>
    <FolderListItem folder={folder} {...props} />
  </MemoryRouter>,
);

test('assigning a folder to a card uses play_card so second swipe works', async () => {
  const registerMusicToCard = vi.fn();
  renderItem({ isSelecting: true, registerMusicToCard });

  await userEvent.setup().click(screen.getByText('Stories'));

  expect(registerMusicToCard).toHaveBeenCalledWith(
    'play_card',
    { folder: 'Kids/Stories', recursive: true },
  );
});

test('tapping a folder plays it recursively', async () => {
  renderItem({});

  await userEvent.setup().click(screen.getByText('Stories'));

  expect(request).toHaveBeenCalledWith(
    'play_folder',
    { folder: 'Kids/Stories', recursive: true },
  );
});
