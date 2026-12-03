import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Button,
  Checkbox,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  FormControlLabel,
  IconButton,
  InputAdornment,
  List,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Stack,
  TextField,
} from '@mui/material';
import LockIcon from '@mui/icons-material/Lock';
import Visibility from '@mui/icons-material/Visibility';
import VisibilityOff from '@mui/icons-material/VisibilityOff';
import WifiIcon from '@mui/icons-material/Wifi';

import request from '../../../utils/request';

// Same rules as the backend (jukebox/wifi_nm.py)
export const validatePassword = (password) => {
  if (!password) return true;
  if (/^[0-9a-fA-F]{64}$/.test(password)) return true;
  return /^[\x20-\x7e]{8,63}$/.test(password);
};

const ssidLength = ssid => new TextEncoder().encode(ssid).length;

const WifiAddDialog = ({ open, onClose, onSaved }) => {
  const { t } = useTranslation();
  const [networks, setNetworks] = useState(null);
  const [scanFailed, setScanFailed] = useState(false);
  const [ssid, setSsid] = useState('');
  const [secure, setSecure] = useState(true);
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [hidden, setHidden] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!open) return undefined;
    let isCurrent = true;
    setNetworks(null);
    setScanFailed(false);
    setSsid('');
    setPassword('');
    setSecure(true);
    setHidden(false);
    setError(null);
    request('scanWifi').then(({ result, error: scanError }) => {
      if (!isCurrent) return;
      if (scanError || !Array.isArray(result)) setScanFailed(true);
      else setNetworks(result);
    });
    return () => {
      isCurrent = false;
    };
  }, [open]);

  const choose = (network) => {
    setSsid(network.ssid);
    setSecure(network.secure);
    setHidden(false);
    setPassword('');
  };

  const ssidInvalid = ssid !== '' && ssidLength(ssid) > 32;
  const passwordInvalid = password !== '' && !validatePassword(password);
  const canSave = ssid.trim() !== '' && !ssidInvalid && !passwordInvalid && (!secure || password !== '');

  const save = async (event) => {
    event.preventDefault();
    if (!canSave) return;
    setSaving(true);
    setError(null);
    const { error: saveError } = await request('addWifi', {
      ssid,
      password: secure ? password : '',
      hidden,
    });
    setSaving(false);
    if (saveError) {
      setError(saveError.message || String(saveError));
      return;
    }
    onSaved(ssid);
  };

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="xs">
      <form onSubmit={save} noValidate>
        <DialogTitle>{t('settings.wifi.add.title')}</DialogTitle>
        <DialogContent>
          <DialogContentText sx={{ marginBottom: 1 }}>
            {t('settings.wifi.add.description')}
          </DialogContentText>
          {networks === null && !scanFailed && <CircularProgress size={24} />}
          {scanFailed && <Alert severity="info">{t('settings.wifi.add.scan-failed')}</Alert>}
          {networks?.length > 0 &&
            <List dense aria-label={t('settings.wifi.add.in-range')} sx={{ maxHeight: 220, overflow: 'auto' }}>
              {networks.map(network => (
                <ListItemButton
                  key={network.ssid}
                  onClick={() => choose(network)}
                  selected={network.ssid === ssid}
                >
                  <ListItemIcon sx={{ minWidth: 36 }}>
                    {network.secure ? <LockIcon fontSize="small" /> : <WifiIcon fontSize="small" />}
                  </ListItemIcon>
                  <ListItemText primary={network.ssid} secondary={`${network.signal}%`} />
                </ListItemButton>
              ))}
            </List>
          }
          <Stack spacing={2} sx={{ marginTop: 2 }}>
            <TextField
              autoComplete="off"
              error={ssidInvalid}
              helperText={ssidInvalid ? t('settings.wifi.add.ssid-invalid') : ''}
              label={t('settings.wifi.add.ssid')}
              onChange={event => setSsid(event.target.value)}
              required
              size="small"
              value={ssid}
            />
            <FormControlLabel
              control={<Checkbox checked={!secure} onChange={event => setSecure(!event.target.checked)} />}
              label={t('settings.wifi.add.open')}
            />
            {secure &&
              <TextField
                autoComplete="new-password"
                error={passwordInvalid}
                helperText={t(passwordInvalid ? 'settings.wifi.add.password-invalid' : 'settings.wifi.add.password-help')}
                label={t('settings.wifi.add.password')}
                onChange={event => setPassword(event.target.value)}
                required
                size="small"
                slotProps={{
                  input: {
                    endAdornment: (
                      <InputAdornment position="end">
                        <IconButton
                          aria-label={t(showPassword ? 'settings.wifi.add.hide-password' : 'settings.wifi.add.show-password')}
                          edge="end"
                          onClick={() => setShowPassword(value => !value)}
                        >
                          {showPassword ? <VisibilityOff /> : <Visibility />}
                        </IconButton>
                      </InputAdornment>
                    ),
                  },
                }}
                type={showPassword ? 'text' : 'password'}
                value={password}
              />
            }
            <FormControlLabel
              control={<Checkbox checked={hidden} onChange={event => setHidden(event.target.checked)} />}
              label={t('settings.wifi.add.hidden')}
            />
            {error && <Alert severity="error">{t('settings.wifi.add.failed', { message: error })}</Alert>}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>{t('general.buttons.cancel')}</Button>
          <Button disabled={!canSave || saving} type="submit">{t('general.buttons.save')}</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
};

export default WifiAddDialog;
