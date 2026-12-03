import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';

import { reportConnection, reportError, resetAppStatus } from '../../utils/app-status';
import AppStatus, { OFFLINE_DELAY_MS } from './index';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key, values) => (values?.message ? `${key}: ${values.message}` : key) }),
}));

beforeEach(() => {
  vi.useFakeTimers();
  act(() => resetAppStatus());
});

afterEach(() => {
  vi.useRealTimers();
});

test('shows the offline banner only after a short delay', () => {
  render(<AppStatus />);
  act(() => reportConnection(false));
  expect(screen.queryByText('status.offline')).toBeNull();

  act(() => vi.advanceTimersByTime(OFFLINE_DELAY_MS));
  expect(screen.getByText('status.offline')).toBeTruthy();

  act(() => reportConnection(true));
  expect(screen.queryByText('status.offline')).toBeNull();
});

test('a quick reconnect shows no banner', () => {
  render(<AppStatus />);
  act(() => reportConnection(false));
  act(() => vi.advanceTimersByTime(OFFLINE_DELAY_MS / 2));
  act(() => reportConnection(true));
  act(() => vi.advanceTimersByTime(OFFLINE_DELAY_MS));
  expect(screen.queryByText('status.offline')).toBeNull();
});

test('shows failed actions', () => {
  render(<AppStatus />);
  act(() => reportConnection(true));
  act(() => reportError('play_folder', 'Spotify is not connected'));
  expect(screen.getByText('status.action-failed: Spotify is not connected')).toBeTruthy();
});
