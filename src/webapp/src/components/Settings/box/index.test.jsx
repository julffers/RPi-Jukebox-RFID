import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../../utils/request';
import { reportConnection, resetAppStatus } from '../../../utils/app-status';
import SettingsBox from './index';

vi.mock('../../../utils/request', () => ({
  default: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key, options) => (options?.defaultValue === '' ? '' : key),
    i18n: { language: 'en' },
  }),
}));

const SETTINGS = {
  values: {
    'pulse.startup_volume': 40,
    'jingle.volume': null,
    'jingle.play_startup_sound': true,
    'jingle.play_shutdown_sound': true,
    'speaking_text.lang': 'de',
    'playermpd.end_of_playlist_next_action': 'none',
    'pulse.toggle_on_connect': true,
    'bluetooth_audio_buttons.enable': true,
    'host.wlan_power.disable_power_down': true,
  },
  restart: ['bluetooth_audio_buttons.enable', 'host.wlan_power.disable_power_down',
    'playermpd.end_of_playlist_next_action', 'pulse.toggle_on_connect'],
  restart_required: [],
  choices: {
    'speaking_text.lang': ['de', 'en'],
    'playermpd.end_of_playlist_next_action': ['none', 'rewind', 'stop'],
  },
};

const backend = (overrides = {}) => async (command, kwargs) => {
  if (command in overrides) return overrides[command](kwargs);
  if (command === 'getBoxSettings') return { result: structuredClone(SETTINGS) };
  if (command === 'setBoxSetting') {
    return {
      result: {
        ...kwargs,
        restart_required: SETTINGS.restart.includes(kwargs.key),
      },
    };
  }
  return { result: null };
};

beforeEach(() => {
  request.mockReset();
  resetAppStatus();
});

test('shows the settings and saves a switch right away', async () => {
  request.mockImplementation(backend());
  render(<SettingsBox />);

  const startupSound = await screen.findByRole('switch', { name: 'settings.box.items.startup-sound.label' });
  expect(startupSound).toBeChecked();
  expect(screen.getByRole('slider', { name: 'settings.box.items.startup-volume.label' })).toHaveValue('40');
  expect(screen.getByText('settings.box.items.jingle-volume.unset')).toBeInTheDocument();
  expect(screen.getByRole('combobox', { name: 'settings.box.items.speech-language.label' }))
    .toHaveTextContent('German (de)');

  await userEvent.setup().click(startupSound);

  expect(request).toHaveBeenCalledWith('setBoxSetting', { key: 'jingle.play_startup_sound', value: false });
  await waitFor(() => expect(startupSound).not.toBeChecked());
  expect(screen.queryByText('settings.box.restart-required')).not.toBeInTheDocument();
});

test('a volume switch sets the volume or removes it', async () => {
  request.mockImplementation(backend());
  render(<SettingsBox />);
  const user = userEvent.setup();

  await user.click(await screen.findByRole('switch', { name: 'settings.box.items.jingle-volume.label' }));
  expect(request).toHaveBeenCalledWith('setBoxSetting', { key: 'jingle.volume', value: 30 });
  expect(await screen.findByRole('slider', { name: 'settings.box.items.jingle-volume.label' })).toHaveValue('30');

  await user.click(screen.getByRole('switch', { name: 'settings.box.items.startup-volume.label' }));
  expect(request).toHaveBeenCalledWith('setBoxSetting', { key: 'pulse.startup_volume', value: null });
  await waitFor(() => expect(screen.getByText('settings.box.items.startup-volume.unset')).toBeInTheDocument());
});

test('a choice is saved from the list', async () => {
  request.mockImplementation(backend());
  render(<SettingsBox />);
  const user = userEvent.setup();

  await user.click(await screen.findByRole('combobox', {
    name: 'settings.box.items.end-of-playlist.label',
  }));
  await user.click(within(screen.getByRole('listbox')).getByRole('option', {
    name: 'settings.box.items.end-of-playlist.choices.rewind',
  }));

  expect(request).toHaveBeenCalledWith('setBoxSetting', {
    key: 'playermpd.end_of_playlist_next_action',
    value: 'rewind',
  });
});

test('a failed change is undone', async () => {
  request.mockImplementation(backend({ setBoxSetting: async () => ({ error: new Error('nope') }) }));
  render(<SettingsBox />);

  const wlan = await screen.findByRole('switch', { name: 'settings.box.items.wlan-power.label' });
  await userEvent.setup().click(wlan);

  await waitFor(() => expect(wlan).toBeChecked());
  expect(screen.queryByText('settings.box.restart-required')).not.toBeInTheDocument();
});

test('a change that needs a restart offers it and reloads afterwards', async () => {
  request.mockImplementation(backend());
  render(<SettingsBox />);
  const user = userEvent.setup();

  await user.click(await screen.findByRole('switch', { name: 'settings.box.items.bluetooth-buttons.label' }));
  expect(await screen.findByText('settings.box.restart-required')).toBeInTheDocument();
  expect(screen.getAllByText(/settings.box.after-restart/).length).toBe(4);

  await user.click(screen.getByRole('button', { name: 'settings.box.restart' }));
  expect(request).toHaveBeenCalledWith('restartService');
  expect(await screen.findByText('settings.box.restarting')).toBeInTheDocument();

  const loads = () => request.mock.calls.filter(([command]) => command === 'getBoxSettings').length;
  expect(loads()).toBe(1);
  act(() => reportConnection(false));
  act(() => reportConnection(true));

  await waitFor(() => expect(loads()).toBe(2));
  // The restarted Jukebox reports no pending changes
  await waitFor(() => expect(screen.queryByText('settings.box.restarting')).not.toBeInTheDocument());
  expect(screen.queryByText('settings.box.restart-required')).not.toBeInTheDocument();
});

test('a loading error is shown in place', async () => {
  request.mockImplementation(async () => ({ error: new Error('offline') }));
  render(<SettingsBox />);

  expect(await screen.findByText('settings.box.error')).toBeInTheDocument();
});
