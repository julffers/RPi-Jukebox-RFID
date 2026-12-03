import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  CircularProgress,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import LockIcon from '@mui/icons-material/Lock';

import { getAuthState, login } from '../../utils/auth-api';
import { getAppStatus, subscribeAppStatus } from '../../utils/app-status';

const Login = ({ onLoggedIn }) => {
  const { t } = useTranslation();
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const submit = async (event) => {
    event.preventDefault();
    if (!password) return;
    setBusy(true);
    setError(null);
    try {
      await login(password);
      onLoggedIn();
    }
    catch (loginError) {
      setBusy(false);
      setPassword('');
      setError(loginError.status === 429 ? 'locked' : loginError.status === 401 ? 'wrong' : 'failed');
    }
  };

  return (
    <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh', padding: 2 }}>
      <Card sx={{ width: '100%', maxWidth: 360 }}>
        <CardContent>
          <Stack component="form" noValidate onSubmit={submit} spacing={2} sx={{ alignItems: 'stretch' }}>
            <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
              <LockIcon color="primary" />
              <Typography component="h1" variant="h6">{t('auth.login.title')}</Typography>
            </Stack>
            <Typography variant="body2">{t('auth.login.description')}</Typography>
            <TextField
              autoComplete="current-password"
              autoFocus
              disabled={busy}
              label={t('auth.password')}
              onChange={event => setPassword(event.target.value)}
              type="password"
              value={password}
            />
            {error && <Alert severity="error">{t(`auth.login.${error}`)}</Alert>}
            <Button disabled={busy || !password} type="submit" variant="contained">
              {t('auth.login.button')}
            </Button>
          </Stack>
        </CardContent>
      </Card>
    </Box>
  );
};

// Shows the login when access protection is on and this browser has no session.
// The app (and its event socket) only starts after login.
const AuthGate = ({ children }) => {
  const [state, setState] = useState('checking');

  const check = useCallback(async () => {
    try {
      const { enabled, authenticated } = await getAuthState();
      setState(enabled && !authenticated ? 'login' : 'open');
    }
    catch {
      // Backend not reachable: the app shows the connection state itself
      setState('open');
    }
  }, []);

  useEffect(() => {
    check();
  }, [check]);

  useEffect(() => {
    let seen = getAppStatus().authRequired;
    return subscribeAppStatus(({ authRequired }) => {
      if (authRequired > seen) {
        seen = authRequired;
        check();
      }
    });
  }, [check]);

  if (state === 'checking') {
    return (
      <Box sx={{ alignItems: 'center', display: 'flex', justifyContent: 'center', minHeight: '100vh' }}>
        <CircularProgress />
      </Box>
    );
  }
  if (state === 'login') {
    return <Login onLoggedIn={() => setState('open')} />;
  }
  return children;
};

export default AuthGate;
export { Login };
