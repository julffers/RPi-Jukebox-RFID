import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { expect, test, vi } from 'vitest';

import request from '../../../utils/request';
import ActionsControls from './actions-controls';


vi.mock('../../../utils/request', () => ({
  default: vi.fn().mockResolvedValue({ result: null }),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: key => ({
      'general.buttons.delete': 'Delete',
      'general.buttons.save': 'Save',
    })[key] || key,
  }),
}));

test('saving a legacy timer card submits restart=true', async () => {
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={['/cards/123/edit']}>
      <Routes>
        <Route
          path="/cards/:cardId/edit"
          element={
            <ActionsControls
              actionData={{
                action: 'timers',
                command: {
                  name: 'timer_shutdown',
                  args: { wait_seconds: 300 },
                },
              }}
              cardId="123"
            />
          }
        />
        <Route path="/cards" element={<div>Cards</div>} />
      </Routes>
    </MemoryRouter>,
  );

  await user.click(screen.getByRole('button', { name: 'Save' }));

  await waitFor(() => {
    expect(request).toHaveBeenCalledWith('registerCard', {
      card_id: '123',
      cmd_alias: 'timer_shutdown',
      overwrite: true,
      args: [300, true],
    });
  });
});

test('save is disabled until an action command is chosen', async () => {
  request.mockClear();
  render(
    <MemoryRouter initialEntries={['/cards/123/edit']}>
      <Routes>
        <Route
          path="/cards/:cardId/edit"
          element={<ActionsControls actionData={{ unsupported: 'player.ctrl.custom()' }} cardId="123" />}
        />
      </Routes>
    </MemoryRouter>,
  );

  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
  expect(request).not.toHaveBeenCalledWith('registerCard', expect.anything());
});

test('saving a card sends its per-card options', async () => {
  request.mockClear();
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={['/cards/register']}>
      <Routes>
        <Route
          path="/cards/*"
          element={
            <ActionsControls
              actionData={{ action: 'audio', command: { name: 'change_volume', args: { step: 5 } } }}
              cardId="0001234567"
              cardOptions={{ ignore_same_id_delay: true }}
            />
          }
        />
      </Routes>
    </MemoryRouter>,
  );

  await user.click(screen.getByRole('button', { name: 'Save' }));

  await waitFor(() => {
    expect(request).toHaveBeenCalledWith('registerCard', {
      card_id: '0001234567',
      cmd_alias: 'change_volume',
      overwrite: true,
      args: [5],
      ignore_same_id_delay: true,
    });
  });
});
