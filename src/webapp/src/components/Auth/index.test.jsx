import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import { getAuthState, login } from '../../utils/auth-api';
import { reportAuthRequired, resetAppStatus } from '../../utils/app-status';
import AuthGate from './index';

vi.mock('../../utils/auth-api', () => ({
  getAuthState: vi.fn(),
  login: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: key => key }),
}));

const renderGate = () => render(<AuthGate><div>The app</div></AuthGate>);

beforeEach(() => {
  getAuthState.mockReset();
  login.mockReset();
  resetAppStatus();
});

test('without protection the app is shown', async () => {
  getAuthState.mockResolvedValue({ enabled: false, authenticated: true });
  renderGate();
  expect(await screen.findByText('The app')).toBeInTheDocument();
});

test('an unreachable backend still shows the app', async () => {
  getAuthState.mockRejectedValue(new Error('offline'));
  renderGate();
  expect(await screen.findByText('The app')).toBeInTheDocument();
});

test('login is required and opens the app', async () => {
  getAuthState.mockResolvedValue({ enabled: true, authenticated: false });
  login.mockRejectedValueOnce(Object.assign(new Error('Wrong password.'), { status: 401 }));
  login.mockResolvedValueOnce({ enabled: true, authenticated: true });
  renderGate();
  const user = userEvent.setup();

  const field = await screen.findByLabelText('auth.password');
  expect(screen.queryByText('The app')).not.toBeInTheDocument();
  await user.type(field, 'falsch{Enter}');
  expect(await screen.findByText('auth.login.wrong')).toBeInTheDocument();

  await user.type(screen.getByLabelText('auth.password'), 'geheim');
  await user.click(screen.getByRole('button', { name: 'auth.login.button' }));
  expect(login).toHaveBeenLastCalledWith('geheim');
  expect(await screen.findByText('The app')).toBeInTheDocument();
});

test('too many attempts are explained', async () => {
  getAuthState.mockResolvedValue({ enabled: true, authenticated: false });
  login.mockRejectedValue(Object.assign(new Error('locked'), { status: 429 }));
  renderGate();

  await userEvent.setup().type(await screen.findByLabelText('auth.password'), 'x{Enter}');
  expect(await screen.findByText('auth.login.locked')).toBeInTheDocument();
});

test('a refused request shows the login again', async () => {
  getAuthState.mockResolvedValue({ enabled: true, authenticated: true });
  renderGate();
  expect(await screen.findByText('The app')).toBeInTheDocument();

  getAuthState.mockResolvedValue({ enabled: true, authenticated: false });
  act(() => reportAuthRequired());

  await waitFor(() => expect(screen.queryByText('The app')).not.toBeInTheDocument());
  expect(screen.getByLabelText('auth.password')).toBeInTheDocument();
});
