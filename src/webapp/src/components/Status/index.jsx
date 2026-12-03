import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Snackbar,
} from '@mui/material';

import {
  clearError,
  getAppStatus,
  subscribeAppStatus,
} from '../../utils/app-status';

// Short reconnects (e.g. a restart of the Jukebox service) do not need a banner
export const OFFLINE_DELAY_MS = 2000;
const ERROR_HIDE_MS = 6000;

const useAppStatus = () => {
  const [status, setStatus] = useState(getAppStatus());
  useEffect(() => subscribeAppStatus(setStatus), []);
  return status;
};

const AppStatus = () => {
  const { t } = useTranslation();
  const { connection, error } = useAppStatus();
  const [showOffline, setShowOffline] = useState(false);

  useEffect(() => {
    if (connection !== 'offline') {
      setShowOffline(false);
      return undefined;
    }
    const timer = setTimeout(() => setShowOffline(true), OFFLINE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [connection]);

  return (
    <>
      {showOffline &&
        <Alert
          role="status"
          severity="warning"
          sx={{
            borderRadius: 0,
            left: 0,
            position: 'fixed',
            right: 0,
            top: 0,
            zIndex: (theme) => theme.zIndex.appBar + 1,
          }}
        >
          {t('status.offline')}
        </Alert>
      }
      <Snackbar
        anchorOrigin={{ horizontal: 'center', vertical: 'top' }}
        autoHideDuration={ERROR_HIDE_MS}
        key={error?.id}
        // While offline the banner explains why actions fail
        onClose={(_event, reason) => {
          if (reason !== 'clickaway') clearError();
        }}
        open={Boolean(error) && !showOffline}
      >
        <Alert onClose={clearError} severity="error" variant="filled">
          {t('status.action-failed', { message: error?.message || '' })}
        </Alert>
      </Snackbar>
    </>
  );
};

export default AppStatus;
