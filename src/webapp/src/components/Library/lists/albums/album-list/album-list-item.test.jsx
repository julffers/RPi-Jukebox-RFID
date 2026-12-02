import { act, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';

import AppSettingsContext from '../../../../../context/appsettings/context';
import request from '../../../../../utils/request';
import AlbumListItem from './album-list-item';

vi.mock('../../../../../utils/request', () => ({
  default: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: key => key }),
}));

let observers = [];

beforeEach(() => {
  vi.useFakeTimers();
  observers = [];
  vi.stubGlobal('IntersectionObserver', class {
    constructor(callback) {
      this.callback = callback;
      observers.push(this);
    }
    observe() {}
    disconnect() {}
  });
  request.mockReset();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const renderItem = (album) => render(
  <AppSettingsContext.Provider value={{ settings: { show_covers: true } }}>
    <MemoryRouter>
      <AlbumListItem albumartist="Reader" album={album} />
    </MemoryRouter>
  </AppSettingsContext.Provider>,
);

const scrollIntoView = async () => {
  await act(async () => {
    observers.forEach((observer) => observer.callback([{ isIntersecting: true }]));
  });
};

test('loads the cover only when the album scrolls into view', async () => {
  request.mockResolvedValue({ result: 'cover-a.jpg' });
  renderItem('Visible');

  expect(request).not.toHaveBeenCalled();
  await scrollIntoView();

  expect(request).toHaveBeenCalledTimes(1);
  expect(screen.getByAltText('Cover')).toHaveAttribute('src', '/cover-cache/cover-a.jpg');
});

test('asks again while the box is still extracting the cover', async () => {
  request
    .mockResolvedValueOnce({ result: 'CACHE_PENDING' })
    .mockResolvedValueOnce({ result: 'cover-b.jpg' });
  renderItem('Pending');

  await scrollIntoView();
  expect(request).toHaveBeenCalledTimes(1);

  await act(async () => {
    await vi.advanceTimersByTimeAsync(1500);
  });

  expect(request).toHaveBeenCalledTimes(2);
  expect(screen.getByAltText('Cover')).toHaveAttribute('src', '/cover-cache/cover-b.jpg');
});
