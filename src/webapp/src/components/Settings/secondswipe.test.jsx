import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../utils/request';
import SettingsSecondSwipe from './secondswipe';

vi.mock('../../utils/request', () => ({
  default: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: key => key }),
}));

beforeEach(() => {
  request.mockReset();
});

test('shows the configured action and saves a new one', async () => {
  request.mockImplementation(async (command) => (
    command === 'getSecondSwipeAction' ? { result: 'toggle' } : { result: 'nothing' }
  ));
  render(<SettingsSecondSwipe />);

  const toggle = await screen.findByRole('radio', { name: 'settings.secondswipe.toggle' });
  expect(toggle).toBeChecked();

  await userEvent.setup().click(screen.getByRole('radio', { name: 'settings.secondswipe.ignore' }));

  expect(request).toHaveBeenCalledWith('setSecondSwipeAction', { action: 'nothing' });
  await waitFor(() => expect(screen.getByRole('radio', { name: 'settings.secondswipe.ignore' })).toBeChecked());
});

test('keeps the previous action if saving fails', async () => {
  request.mockImplementation(async (command) => (
    command === 'getSecondSwipeAction' ? { result: 'toggle' } : { error: new Error('offline') }
  ));
  render(<SettingsSecondSwipe />);

  await userEvent.setup().click(await screen.findByRole('radio', { name: 'settings.secondswipe.skip' }));

  expect(await screen.findByText('settings.secondswipe.error')).toBeInTheDocument();
  expect(screen.getByRole('radio', { name: 'settings.secondswipe.toggle' })).toBeChecked();
});

test('explains an action that was set in the configuration file', async () => {
  request.mockResolvedValue({ result: 'replay_if_stopped' });
  render(<SettingsSecondSwipe />);

  expect(await screen.findByText('settings.secondswipe.other')).toBeInTheDocument();
  screen.getAllByRole('radio').forEach((radio) => expect(radio).not.toBeChecked());
});
