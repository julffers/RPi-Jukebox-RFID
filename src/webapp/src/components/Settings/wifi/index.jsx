import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Button,
  Card,
  CardActions,
  CardContent,
  CardHeader,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  Divider,
  IconButton,
  List,
  ListItem,
  ListItemText,
  Stack,
} from '@mui/material';
import DeleteIcon from '@mui/icons-material/Delete';

import request from '../../../utils/request';
import WifiAddDialog from './add-dialog';

const ConfirmDialog = ({ confirm, onClose }) => {
  const { t } = useTranslation();
  if (!confirm) return null;
  const { kind, network, run } = confirm;

  return (
    <Dialog open onClose={onClose}>
      <DialogTitle>{t(`settings.wifi.${kind}.title`, { ssid: network.ssid })}</DialogTitle>
      <DialogContent>
        <DialogContentText>{t(`settings.wifi.${kind}.description`, { ssid: network.ssid })}</DialogContentText>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>{t('general.buttons.cancel')}</Button>
        <Button onClick={run} color={kind === 'delete' ? 'error' : 'primary'}>
          {t(`settings.wifi.${kind}.confirm`)}
        </Button>
      </DialogActions>
    </Dialog>
  );
};

const SettingsWifi = () => {
  const { t } = useTranslation();
  const [status, setStatus] = useState(null);
  const [hasError, setHasError] = useState(false);
  const [loadCount, setLoadCount] = useState(0);
  const [addOpen, setAddOpen] = useState(false);
  const [confirm, setConfirm] = useState(null);
  const [message, setMessage] = useState(null);

  useEffect(() => {
    let isCurrent = true;
    (async () => {
      const { result, error } = await request('getWifiStatus');
      if (!isCurrent) return;
      setHasError(Boolean(error || !result));
      if (result) setStatus(result);
    })();
    return () => {
      isCurrent = false;
    };
  }, [loadCount]);

  const reload = () => setLoadCount(count => count + 1);

  const askDelete = network => setConfirm({
    kind: 'delete',
    network,
    run: async () => {
      setConfirm(null);
      const { error } = await request('deleteWifi', { uuid: network.uuid });
      if (!error) setMessage({ severity: 'success', text: t('settings.wifi.delete.done', { ssid: network.ssid }) });
      reload();
    },
  });

  const askConnect = network => setConfirm({
    kind: 'connect',
    network,
    run: async () => {
      setConfirm(null);
      const { error } = await request('connectWifi', { uuid: network.uuid });
      if (!error) setMessage({ severity: 'info', text: t('settings.wifi.connect.done', { ssid: network.ssid }) });
    },
  });

  const saved = (ssid) => {
    setAddOpen(false);
    setMessage({ severity: 'success', text: t('settings.wifi.add.done', { ssid }) });
    reload();
  };

  const device = status?.device;

  return (
    <Card>
      <CardHeader
        title={t('settings.wifi.title')}
        subheader={device?.connection && device.state === 'connected'
          ? t('settings.wifi.connected', { device: device.device })
          : undefined}
      />
      <Divider />
      <CardContent>
        {hasError && <Alert severity="error">{t('settings.wifi.error')}</Alert>}
        {!status && !hasError && <CircularProgress />}
        {status && !status.available &&
          <Alert severity="info">{t('settings.wifi.not-available')}</Alert>
        }
        {message &&
          <Alert severity={message.severity} onClose={() => setMessage(null)} sx={{ marginBottom: 1 }}>
            {message.text}
          </Alert>
        }
        {status?.available && status.networks.length === 0 &&
          <Alert severity="info">{t('settings.wifi.none-saved')}</Alert>
        }
        {status?.available && status.networks.length > 0 &&
          <List aria-label={t('settings.wifi.saved')} disablePadding>
            {status.networks.map(network => (
              <ListItem
                disableGutters
                key={network.uuid}
                secondaryAction={!network.active &&
                  <IconButton
                    aria-label={t('settings.wifi.delete.title', { ssid: network.ssid })}
                    edge="end"
                    onClick={() => askDelete(network)}
                  >
                    <DeleteIcon />
                  </IconButton>
                }
              >
                <ListItemText
                  primary={
                    <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                      <span>{network.ssid}</span>
                      {network.active &&
                        <Chip color="primary" label={t('settings.wifi.active')} size="small" />
                      }
                    </Stack>
                  }
                  secondary={!network.active &&
                    <Button onClick={() => askConnect(network)} size="small" sx={{ marginLeft: -1 }}>
                      {t('settings.wifi.connect.button')}
                    </Button>
                  }
                  slotProps={{ secondary: { component: 'div' } }}
                />
              </ListItem>
            ))}
          </List>
        }
      </CardContent>
      {status?.available &&
        <CardActions sx={{ justifyContent: 'flex-end' }}>
          <Button onClick={() => setAddOpen(true)} size="small">{t('settings.wifi.add.button')}</Button>
        </CardActions>
      }
      <WifiAddDialog open={addOpen} onClose={() => setAddOpen(false)} onSaved={saved} />
      <ConfirmDialog confirm={confirm} onClose={() => setConfirm(null)} />
    </Card>
  );
};

export default SettingsWifi;
