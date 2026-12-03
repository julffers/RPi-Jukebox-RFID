import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, test, vi } from 'vitest';

import ManualCardId, { isValidCardId } from './manual-card-id';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: key => key }),
}));

test('card IDs are limited to characters that are safe in URLs', () => {
  expect(isValidCardId('0001234567')).toBe(true);
  expect(isValidCardId('04:a2:3f:1b')).toBe(true);
  expect(isValidCardId('12 34')).toBe(false);
  expect(isValidCardId('a/b')).toBe(false);
  expect(isValidCardId('a#b')).toBe(false);
  expect(isValidCardId('x'.repeat(65))).toBe(false);
});

test('a typed card ID is applied with Enter and keeps leading zeros', async () => {
  const user = userEvent.setup();
  const onSubmit = vi.fn();
  render(<ManualCardId onSubmit={onSubmit} />);

  const apply = screen.getByRole('button', { name: 'cards.form.manual-card-id-apply' });
  expect(apply).toBeDisabled();

  await user.type(screen.getByLabelText('cards.form.manual-card-id'), ' 0001234567 {Enter}');
  expect(onSubmit).toHaveBeenCalledWith('0001234567');
});

test('an invalid card ID is not applied', async () => {
  const user = userEvent.setup();
  const onSubmit = vi.fn();
  render(<ManualCardId onSubmit={onSubmit} />);

  await user.type(screen.getByLabelText('cards.form.manual-card-id'), '12/34{Enter}');
  expect(onSubmit).not.toHaveBeenCalled();
  expect(screen.getByText('cards.form.manual-card-id-invalid')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'cards.form.manual-card-id-apply' })).toBeDisabled();
});
