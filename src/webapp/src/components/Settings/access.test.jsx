import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import { getAuthState, logout, removePassword, setPassword } from '../../utils/auth-api';
import { getAppStatus, resetAppStatus } from '../../utils/app-status';
import SettingsAccess from './access';

vi.mock('../../utils/auth-api', () => ({
  getAuthState: vi.fn(),
  logout: vi.fn(),
  removePassword: vi.fn(),
  setPassword: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: key => key }),
}));

beforeEach(() => {
  vi.resetAllMocks();
  resetAppStatus();
});

test('a password is set after typing it twice', async () => {
  getAuthState.mockResolvedValue({ enabled: false, authenticated: true });
  setPassword.mockResolvedValue({ enabled: true, authenticated: true });
  render(<SettingsAccess />);
  const user = userEvent.setup();

  expect(await screen.findByText('settings.access.off')).toBeInTheDocument();
  const save = screen.getByRole('button', { name: 'settings.access.enable' });
  await user.type(screen.getByLabelText('auth.password'), 'geheim');
  await user.type(screen.getByLabelText('settings.access.repeat'), 'geheiM');
  expect(screen.getByText('settings.access.mismatch')).toBeInTheDocument();
  expect(save).toBeDisabled();

  await user.clear(screen.getByLabelText('settings.access.repeat'));
  await user.type(screen.getByLabelText('settings.access.repeat'), 'geheim');
  await user.click(save);

  expect(setPassword).toHaveBeenCalledWith('geheim');
  expect(await screen.findByText('settings.access.enabled')).toBeInTheDocument();
  expect(screen.getByText('settings.access.on')).toBeInTheDocument();
});

test('protection can be switched off and the browser logged out', async () => {
  getAuthState.mockResolvedValue({ enabled: true, authenticated: true });
  removePassword.mockResolvedValue({ enabled: false, authenticated: true });
  logout.mockResolvedValue({});
  render(<SettingsAccess />);
  const user = userEvent.setup();

  await user.click(await screen.findByRole('button', { name: 'settings.access.logout' }));
  expect(logout).toHaveBeenCalled();
  expect(getAppStatus().authRequired).toBe(1);

  await user.click(screen.getByRole('button', { name: 'settings.access.disable' }));
  expect(removePassword).toHaveBeenCalled();
  expect(await screen.findByText('settings.access.disabled')).toBeInTheDocument();
  expect(screen.getByText('settings.access.off')).toBeInTheDocument();
});

test('errors are shown', async () => {
  getAuthState.mockResolvedValue({ enabled: false, authenticated: true });
  setPassword.mockRejectedValue(new Error('nope'));
  render(<SettingsAccess />);
  const user = userEvent.setup();

  await user.type(await screen.findByLabelText('auth.password'), 'geheim');
  await user.type(screen.getByLabelText('settings.access.repeat'), 'geheim');
  await user.click(screen.getByRole('button', { name: 'settings.access.enable' }));
  expect(await screen.findByText('settings.access.failed')).toBeInTheDocument();
});
