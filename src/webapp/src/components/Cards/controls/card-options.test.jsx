import { useState } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, test, vi } from 'vitest';

import CardOptions, { pickCardOptions } from './card-options';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: key => key }),
}));

test('pickCardOptions keeps only enabled per-card options', () => {
  expect(pickCardOptions({
    func: 'play',
    ignore_same_id_delay: true,
    ignore_card_removal_action: false,
  })).toEqual({ ignore_same_id_delay: true });
  expect(pickCardOptions(undefined)).toEqual({});
});

test('switches add and remove options', async () => {
  const user = userEvent.setup();
  let latest;
  const Wrapper = () => {
    const [options, setOptions] = useState({ ignore_card_removal_action: true });
    latest = options;
    return <CardOptions cardOptions={options} setCardOptions={setOptions} />;
  };
  render(<Wrapper />);

  const repeat = screen.getByRole('switch', { name: 'cards.options.ignore_same_id_delay.label' });
  const removal = screen.getByRole('switch', { name: 'cards.options.ignore_card_removal_action.label' });
  expect(repeat).not.toBeChecked();
  expect(removal).toBeChecked();

  await user.click(repeat);
  await user.click(removal);
  expect(latest).toEqual({ ignore_same_id_delay: true });
});
