import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Button,
  Stack,
  TextField,
} from '@mui/material';

// Card IDs end up in the URL of the edit page and as keys in cards.yaml
const CARD_ID_PATTERN = /^[A-Za-z0-9_.:-]{1,64}$/;

const isValidCardId = (value) => CARD_ID_PATTERN.test(value);

const ManualCardId = ({ onSubmit }) => {
  const { t } = useTranslation();
  const [value, setValue] = useState('');
  const cardId = value.trim();
  const invalid = cardId !== '' && !isValidCardId(cardId);

  const handleSubmit = (event) => {
    event.preventDefault();
    if (cardId && !invalid) onSubmit(cardId);
  };

  return (
    <Stack
      component="form"
      direction="row"
      noValidate
      onSubmit={handleSubmit}
      spacing={1}
      sx={{ alignItems: 'flex-start', marginTop: '20px' }}
    >
      <TextField
        autoComplete="off"
        error={invalid}
        helperText={t(invalid ? 'cards.form.manual-card-id-invalid' : 'cards.form.manual-card-id-help')}
        label={t('cards.form.manual-card-id')}
        onChange={event => setValue(event.target.value)}
        size="small"
        slotProps={{ htmlInput: { inputMode: 'text', spellCheck: false } }}
        sx={{ flexGrow: 1 }}
        value={value}
      />
      <Button
        disabled={!cardId || invalid}
        sx={{ height: '40px' }}
        type="submit"
        variant="outlined"
      >
        {t('cards.form.manual-card-id-apply')}
      </Button>
    </Stack>
  );
};

export default ManualCardId;
export { isValidCardId };
