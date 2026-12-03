import { omit } from 'ramda';
import { useTranslation } from 'react-i18next';

import {
  FormControlLabel,
  FormGroup,
  FormHelperText,
  Switch,
  Typography,
} from '@mui/material';

// Per-card options of the RFID reader, stored next to the card action in cards.yaml
const CARD_OPTIONS = ['ignore_same_id_delay', 'ignore_card_removal_action'];

const pickCardOptions = (card = {}) => CARD_OPTIONS.reduce(
  (options, key) => (card[key] === true ? { ...options, [key]: true } : options),
  {},
);

const CardOptions = ({ cardOptions, setCardOptions }) => {
  const { t } = useTranslation();

  const handleChange = key => (event) => {
    const { checked } = event.target;
    setCardOptions(options => (
      checked ? { ...options, [key]: true } : omit([key], options)
    ));
  };

  return (
    <FormGroup sx={{ marginTop: '30px' }}>
      <Typography>{t('cards.options.title')}</Typography>
      {CARD_OPTIONS.map(key => (
        <div key={key}>
          <FormControlLabel
            control={
              <Switch
                checked={cardOptions[key] === true}
                onChange={handleChange(key)}
              />
            }
            label={t(`cards.options.${key}.label`)}
          />
          <FormHelperText sx={{ marginTop: 0, marginLeft: '48px' }}>
            {t(`cards.options.${key}.help`)}
          </FormHelperText>
        </div>
      ))}
    </FormGroup>
  );
};

export default CardOptions;
export { CARD_OPTIONS, pickCardOptions };
