import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../../utils/request';
import SettingsWifi from './index';
import { validatePassword } from './add-dialog';

vi.mock('../../../utils/request', () => ({
  default: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key, options) => (options?.ssid ? `${key} ${options.ssid}` : key),
  }),
}));

const STATUS = {
  available: true,
  device: { device: 'wlan0', state: 'connected', connection: 'preconfigured' },
  networks: [
    { uuid: 'u1', name: 'preconfigured', ssid: 'Zuhause', active: true, hidden: false, priority: 0 },
    { uuid: 'u2', name: 'Oma', ssid: 'Oma', active: false, hidden: false, priority: 0 },
  ],
};

const SCAN = [
  { ssid: 'Nachbar', signal: 80, secure: true, in_use: false },
  { ssid: 'Cafe', signal: 30, secure: false, in_use: false },
];

const backend = (overrides = {}) => async (command, kwargs) => {
  if (command in overrides) return overrides[command](kwargs);
  switch (command) {
    case 'getWifiStatus': return { result: STATUS };
    case 'scanWifi': return { result: SCAN };
    default: return { result: null };
  }
};

beforeEach(() => {
  request.mockReset();
});

test('validatePassword follows the WPA rules', () => {
  expect(validatePassword('')).toBe(true);
  expect(validatePassword('geheim123')).toBe(true);
  expect(validatePassword('kurz')).toBe(false);
  expect(validatePassword('umlaut-ä-pass')).toBe(false);
  expect(validatePassword('a'.repeat(64))).toBe(true);
  expect(validatePassword('g'.repeat(64))).toBe(false);
});

test('lists saved networks, the one in use cannot be removed', async () => {
  request.mockImplementation(backend());
  render(<SettingsWifi />);

  const list = await screen.findByRole('list', { name: 'settings.wifi.saved' });
  expect(within(list).getByText('Zuhause')).toBeInTheDocument();
  expect(within(list).getByText('settings.wifi.active')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'settings.wifi.delete.title Zuhause' })).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'settings.wifi.delete.title Oma' })).toBeInTheDocument();
});

test('a network from the scan is saved with its password', async () => {
  request.mockImplementation(backend());
  render(<SettingsWifi />);
  const user = userEvent.setup();

  await user.click(await screen.findByRole('button', { name: 'settings.wifi.add.button' }));
  const dialog = await screen.findByRole('dialog');
  await user.click(await within(dialog).findByText('Nachbar'));
  const save = within(dialog).getByRole('button', { name: 'general.buttons.save' });
  expect(save).toBeDisabled();

  await user.type(within(dialog).getByLabelText(/settings.wifi.add.password/), 'kurz');
  expect(within(dialog).getByText('settings.wifi.add.password-invalid')).toBeInTheDocument();
  await user.type(within(dialog).getByLabelText(/settings.wifi.add.password/), 'genug123');
  await user.click(save);

  expect(request).toHaveBeenCalledWith('addWifi', { ssid: 'Nachbar', password: 'kurzgenug123', hidden: false });
  expect(await screen.findByText('settings.wifi.add.done Nachbar')).toBeInTheDocument();
  await waitFor(() => expect(request.mock.calls.filter(([c]) => c === 'getWifiStatus').length).toBe(2));
});

test('an open network needs no password', async () => {
  request.mockImplementation(backend());
  render(<SettingsWifi />);
  const user = userEvent.setup();

  await user.click(await screen.findByRole('button', { name: 'settings.wifi.add.button' }));
  const dialog = await screen.findByRole('dialog');
  await user.click(await within(dialog).findByText('Cafe'));
  expect(within(dialog).queryByLabelText(/settings.wifi.add.password/)).not.toBeInTheDocument();
  await user.click(within(dialog).getByRole('button', { name: 'general.buttons.save' }));

  expect(request).toHaveBeenCalledWith('addWifi', { ssid: 'Cafe', password: '', hidden: false });
});

test('a hidden network can be entered by hand when the scan fails', async () => {
  request.mockImplementation(backend({ scanWifi: async () => ({ error: new Error('busy') }) }));
  render(<SettingsWifi />);
  const user = userEvent.setup();

  await user.click(await screen.findByRole('button', { name: 'settings.wifi.add.button' }));
  const dialog = await screen.findByRole('dialog');
  expect(await within(dialog).findByText('settings.wifi.add.scan-failed')).toBeInTheDocument();
  await user.type(within(dialog).getByLabelText(/settings.wifi.add.ssid/), 'Geheim');
  await user.type(within(dialog).getByLabelText(/settings.wifi.add.password/), 'passwort1');
  await user.click(within(dialog).getByLabelText('settings.wifi.add.hidden'));
  await user.click(within(dialog).getByRole('button', { name: 'general.buttons.save' }));

  expect(request).toHaveBeenCalledWith('addWifi', { ssid: 'Geheim', password: 'passwort1', hidden: true });
});

test('a backend error keeps the dialog open', async () => {
  request.mockImplementation(backend({ addWifi: async () => ({ error: { message: 'psk invalid' } }) }));
  render(<SettingsWifi />);
  const user = userEvent.setup();

  await user.click(await screen.findByRole('button', { name: 'settings.wifi.add.button' }));
  const dialog = await screen.findByRole('dialog');
  await user.click(await within(dialog).findByText('Cafe'));
  await user.click(within(dialog).getByRole('button', { name: 'general.buttons.save' }));

  expect(await within(dialog).findByText('settings.wifi.add.failed')).toBeInTheDocument();
});

test('removing and switching ask first', async () => {
  request.mockImplementation(backend());
  render(<SettingsWifi />);
  const user = userEvent.setup();

  await user.click(await screen.findByRole('button', { name: 'settings.wifi.delete.title Oma' }));
  await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'settings.wifi.delete.confirm' }));
  expect(request).toHaveBeenCalledWith('deleteWifi', { uuid: 'u2' });

  await user.click(screen.getByRole('button', { name: 'settings.wifi.connect.button' }));
  const dialog = screen.getByRole('dialog');
  expect(within(dialog).getByText('settings.wifi.connect.description Oma')).toBeInTheDocument();
  await user.click(within(dialog).getByRole('button', { name: 'settings.wifi.connect.confirm' }));
  expect(request).toHaveBeenCalledWith('connectWifi', { uuid: 'u2' });
  expect(await screen.findByText('settings.wifi.connect.done Oma')).toBeInTheDocument();
});

test('systems without NetworkManager say so', async () => {
  request.mockImplementation(backend({
    getWifiStatus: async () => ({ result: { available: false, device: null, networks: [] } }),
  }));
  render(<SettingsWifi />);

  expect(await screen.findByText('settings.wifi.not-available')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'settings.wifi.add.button' })).not.toBeInTheDocument();
});
