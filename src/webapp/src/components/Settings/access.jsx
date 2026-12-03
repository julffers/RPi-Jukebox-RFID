import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Button,
  Card,
  CardContent,
  CardHeader,
  CircularProgress,
  Divider,
  Stack,
  TextField,
} from '@mui/material';

import {
  getAuthState,
  logout,
  removePassword,
  setPassword,
} from '../../utils/auth-api';
import { reportAuthRequired } from '../../utils/app-status';

const MIN_LENGTH = 4;

const SettingsAccess = () => {
  const { t } = useTranslation();
  const [enabled, setEnabled] = useState(null);
  const [password, setNewPassword] = useState('');
  const [repeat, setRepeat] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);

  useEffect(() => {
    let isCurrent = true;
    getAuthState()
      .then(state => isCurrent && setEnabled(state.enabled))
      .catch(() => isCurrent && setMessage({ severity: 'error', key: 'load-failed' }));
    return () => {
      isCurrent = false;
    };
  }, []);

  const tooShort = password !== '' && password.length < MIN_LENGTH;
  const mismatch = repeat !== '' && repeat !== password;
  const canSave = password.length >= MIN_LENGTH && password === repeat;

  const run = async (action, successKey, nextEnabled) => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      setEnabled(nextEnabled);
      setNewPassword('');
      setRepeat('');
      setMessage({ severity: 'success', key: successKey });
    }
    catch (error) {
      setMessage({ severity: 'error', key: 'failed', detail: error.message });
    }
    setBusy(false);
  };

  const save = (event) => {
    event.preventDefault();
    if (canSave) run(() => setPassword(password), enabled ? 'changed' : 'enabled', true);
  };

  const doLogout = async () => {
    try {
      await logout();
    }
    finally {
      // Shows the login page
      reportAuthRequired();
    }
  };

  return (
    <Card>
      <CardHeader title={t('settings.access.title')} subheader={t('settings.access.description')} />
      <Divider />
      <CardContent>
        {enabled === null && !message && <CircularProgress />}
        {message &&
          <Alert severity={message.severity} sx={{ marginBottom: 2 }} onClose={() => setMessage(null)}>
            {t(`settings.access.${message.key}`, { message: message.detail })}
          </Alert>
        }
        {enabled !== null &&
          <>
            <Alert severity={enabled ? 'success' : 'info'} sx={{ marginBottom: 2 }}>
              {t(enabled ? 'settings.access.on' : 'settings.access.off')}
            </Alert>
            <Stack component="form" noValidate onSubmit={save} spacing={2}>
              <TextField
                autoComplete="new-password"
                error={tooShort}
                helperText={t('settings.access.password-help', { count: MIN_LENGTH })}
                label={t(enabled ? 'settings.access.new-password' : 'auth.password')}
                onChange={event => setNewPassword(event.target.value)}
                size="small"
                type="password"
                value={password}
              />
              <TextField
                autoComplete="new-password"
                error={mismatch}
                helperText={mismatch ? t('settings.access.mismatch') : ' '}
                label={t('settings.access.repeat')}
                onChange={event => setRepeat(event.target.value)}
                size="small"
                type="password"
                value={repeat}
              />
              <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', justifyContent: 'flex-end', rowGap: 1 }}>
                {enabled &&
                  <>
                    <Button disabled={busy} onClick={doLogout} size="small">
                      {t('settings.access.logout')}
                    </Button>
                    <Button
                      color="error"
                      disabled={busy}
                      onClick={() => run(removePassword, 'disabled', false)}
                      size="small"
                    >
                      {t('settings.access.disable')}
                    </Button>
                  </>
                }
                <Button disabled={busy || !canSave} size="small" type="submit" variant="outlined">
                  {t(enabled ? 'settings.access.change' : 'settings.access.enable')}
                </Button>
              </Stack>
            </Stack>
          </>
        }
      </CardContent>
    </Card>
  );
};

export default SettingsAccess;
