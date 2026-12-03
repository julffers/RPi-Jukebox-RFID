import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../../utils/request';
import SettingsSystem, { formatDuration } from './index';

vi.mock('../../../utils/request', () => ({
  default: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key, options) => (options && Object.keys(options).length ? `${key} ${JSON.stringify(options)}` : key),
    i18n: { language: 'en' },
  }),
}));

const INFO = {
  hostname: 'phoniebox',
  model: 'Raspberry Pi Zero 2 W Rev 1.0',
  os: 'Debian GNU/Linux 13 (trixie)',
  kernel: '6.12.0',
  python: '3.13.5',
  uptime_sec: 93784,
  memory: { total: 427736 * 1024, available: 200000 * 1024 },
  load: [0.5, 0.4, 0.3],
  version: '3.7.0-alpha',
  git: 'abc123',
  jukebox_start: 1_700_000_000,
  plugins_failed: {},
  debug_logging: false,
};

const LOGS = {
  app: { log: 'app', file: 'app.log', lines: ['INFO start', 'DEBUG detail', 'ERROR broken'], truncated: true },
  errors: { log: 'errors', file: 'errors.log', lines: ['ERROR broken'], truncated: false },
};

const backend = (overrides = {}) => async (command, kwargs) => {
  if (command in overrides) return overrides[command](kwargs);
  switch (command) {
    case 'getSystemInfo': return { result: INFO };
    case 'getThrottled': return { result: 'All OK - not throttled' };
    case 'getDebugLogging': return { result: false };
    case 'setDebugLogging': return { result: kwargs.enabled };
    case 'getLogTail': return { result: LOGS[kwargs.log] };
    default: return { result: null };
  }
};

const renderPage = () => render(<MemoryRouter><SettingsSystem /></MemoryRouter>);

beforeEach(() => {
  request.mockReset();
});

test('formatDuration shows days, hours and minutes', () => {
  expect(formatDuration(93784)).toBe('1 d 2 h 3 min');
  expect(formatDuration(3700)).toBe('1 h 1 min');
  expect(formatDuration(59)).toBe('0 min');
  expect(formatDuration(null)).toBe(null);
});

test('shows the system info', async () => {
  request.mockImplementation(backend());
  renderPage();

  expect(await screen.findByText('Raspberry Pi Zero 2 W Rev 1.0')).toBeInTheDocument();
  expect(screen.getByText('Debian GNU/Linux 13 (trixie)')).toBeInTheDocument();
  expect(screen.getByText('1 d 2 h 3 min')).toBeInTheDocument();
  expect(screen.getByText('0.50 / 0.40 / 0.30')).toBeInTheDocument();
  expect(await screen.findByText('All OK - not throttled')).toBeInTheDocument();
  expect(screen.getByText(/settings.system.info.memory-value/)).toHaveTextContent('195 MB');
});

test('failed plugins are pointed out', async () => {
  request.mockImplementation(backend({
    getSystemInfo: async () => ({ result: { ...INFO, plugins_failed: { gpio: 'error' } } }),
  }));
  renderPage();

  expect(await screen.findByText(/settings.system.info.plugins-failed/)).toHaveTextContent('gpio');
});

test('shows the log, filters it and switches to the error log', async () => {
  request.mockImplementation(backend());
  renderPage();
  const user = userEvent.setup();

  const log = await screen.findByRole('log');
  expect(log).toHaveTextContent('INFO start');
  expect(log).toHaveTextContent('DEBUG detail');
  expect(request).toHaveBeenCalledWith('getLogTail', { log: 'app', lines: 300 });

  await user.type(screen.getByLabelText('settings.system.log.filter'), 'debug');
  expect(screen.getByRole('log')).toHaveTextContent('DEBUG detail');
  expect(screen.getByRole('log')).not.toHaveTextContent('INFO start');
  await user.clear(screen.getByLabelText('settings.system.log.filter'));

  await user.click(screen.getByRole('button', { name: 'settings.system.log.errors' }));
  await waitFor(() => expect(screen.getByRole('log')).not.toHaveTextContent('INFO start'));
  expect(screen.getByRole('log')).toHaveTextContent('ERROR broken');
  expect(request).toHaveBeenCalledWith('getLogTail', { log: 'errors', lines: 300 });
});

test('a missing log file is explained', async () => {
  request.mockImplementation(backend({
    getLogTail: async () => ({ result: { log: 'app', file: null, lines: [], truncated: false } }),
  }));
  renderPage();

  expect(await screen.findByText('settings.system.log.no-file')).toBeInTheDocument();
});

test('debug logging is switched and the log reloaded', async () => {
  request.mockImplementation(backend());
  renderPage();
  const user = userEvent.setup();

  const debug = await screen.findByRole('switch', { name: 'settings.system.log.debug' });
  expect(debug).not.toBeChecked();
  await screen.findByRole('log');
  const tailCalls = () => request.mock.calls.filter(([command]) => command === 'getLogTail').length;
  expect(tailCalls()).toBe(1);

  await user.click(debug);

  expect(request).toHaveBeenCalledWith('setDebugLogging', { enabled: true });
  await waitFor(() => expect(debug).toBeChecked());
  await waitFor(() => expect(tailCalls()).toBe(2));
});
