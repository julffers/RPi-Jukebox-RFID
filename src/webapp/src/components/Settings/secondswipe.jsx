import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Card,
  CardContent,
  CardHeader,
  CircularProgress,
  Divider,
  FormControlLabel,
  Radio,
  RadioGroup,
} from '@mui/material';

import request from '../../utils/request';

// Backend action for each option. 'none' starts the folder again (and resumes it if resume is on).
export const SECOND_SWIPE_ACTIONS = [
  { action: 'none', label: 'restart' },
  { action: 'toggle', label: 'toggle' },
  { action: 'skip', label: 'skip' },
  { action: 'rewind', label: 'rewind' },
  { action: 'nothing', label: 'ignore' },
];

const SettingsSecondSwipe = () => {
  const { t } = useTranslation();
  const [action, setAction] = useState(null);
  const [hasError, setHasError] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    let isCurrent = true;
    (async () => {
      const { result, error } = await request('getSecondSwipeAction');
      if (!isCurrent) return;
      if (error || typeof result !== 'string') setHasError(true);
      else setAction(result);
    })();
    return () => {
      isCurrent = false;
    };
  }, []);

  const changeAction = async (event) => {
    const newAction = event.target.value;
    const previousAction = action;
    setAction(newAction);
    setIsSaving(true);
    setHasError(false);
    const { error } = await request('setSecondSwipeAction', { action: newAction });
    setIsSaving(false);
    if (error) {
      setAction(previousAction);
      setHasError(true);
    }
  };

  const isKnownAction = SECOND_SWIPE_ACTIONS.some((option) => option.action === action);

  return (
    <Card>
      <CardHeader
        title={t('settings.secondswipe.title')}
        subheader={t('settings.secondswipe.description')}
      />
      <Divider />
      <CardContent>
        {hasError &&
          <Alert severity="error" sx={{ marginBottom: 2 }}>
            {t('settings.secondswipe.error')}
          </Alert>
        }
        {action === null && !hasError && <CircularProgress />}
        {action !== null && !isKnownAction &&
          <Alert severity="info" sx={{ marginBottom: 2 }}>
            {t('settings.secondswipe.other', { action })}
          </Alert>
        }
        {action !== null &&
          <RadioGroup
            aria-label={t('settings.secondswipe.title')}
            name="second-swipe-action"
            onChange={changeAction}
            value={isKnownAction ? action : ''}
          >
            {SECOND_SWIPE_ACTIONS.map((option) => (
              <FormControlLabel
                control={<Radio />}
                disabled={isSaving}
                key={option.action}
                label={t(`settings.secondswipe.${option.label}`)}
                sx={{ minHeight: 44 }}
                value={option.action}
              />
            ))}
          </RadioGroup>
        }
      </CardContent>
    </Card>
  );
};

export default SettingsSecondSwipe;
