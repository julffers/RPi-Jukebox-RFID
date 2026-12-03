import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  CardHeader,
  CircularProgress,
  Divider,
  FormControlLabel,
  FormHelperText,
  MenuItem,
  Slider,
  Switch,
  TextField,
  Typography,
} from '@mui/material';

import request from '../../../utils/request';
import { subscribeAppStatus } from '../../../utils/app-status';

// Give up waiting for the Jukebox to come back after this time
const RESTART_TIMEOUT_MS = 90_000;

// Settings from jukebox.yaml, grouped as shown. The backend checks every value
// (src/jukebox/jukebox/box_settings.py) and says which ones need a restart.
export const SECTIONS = [
  {
    id: 'sound',
    items: [
      { key: 'pulse.startup_volume', id: 'startup-volume', type: 'volume', fallback: 40 },
      { key: 'jingle.play_startup_sound', id: 'startup-sound', type: 'switch' },
      { key: 'jingle.play_shutdown_sound', id: 'shutdown-sound', type: 'switch' },
      { key: 'jingle.volume', id: 'jingle-volume', type: 'volume', fallback: 30 },
    ],
  },
  {
    id: 'playback',
    items: [
      { key: 'playermpd.end_of_playlist_next_action', id: 'end-of-playlist', type: 'select' },
    ],
  },
  {
    id: 'speech',
    items: [
      { key: 'speaking_text.lang', id: 'speech-language', type: 'language' },
    ],
  },
  {
    id: 'devices',
    items: [
      { key: 'pulse.toggle_on_connect', id: 'toggle-on-connect', type: 'switch' },
      { key: 'bluetooth_audio_buttons.enable', id: 'bluetooth-buttons', type: 'switch' },
      { key: 'host.wlan_power.disable_power_down', id: 'wlan-power', type: 'switch' },
    ],
  },
];

const languageName = (code, locale) => {
  try {
    const name = new Intl.DisplayNames([locale], { type: 'language' }).of(code);
    return name && name !== code ? `${name} (${code})` : code;
  }
  catch {
    return code;
  }
};

const VolumeSetting = ({ item, value, label, onChange, disabled }) => {
  const { t } = useTranslation();
  const [sliderValue, setSliderValue] = useState(value ?? item.fallback);

  useEffect(() => {
    if (value !== null && value !== undefined) setSliderValue(value);
  }, [value]);

  const isSet = value !== null && value !== undefined;

  return (
    <>
      <FormControlLabel
        control={
          <Switch
            checked={isSet}
            disabled={disabled}
            onChange={event => onChange(event.target.checked ? sliderValue : null)}
          />
        }
        label={label}
      />
      {isSet &&
        <Box sx={{ paddingX: 2, display: 'flex', alignItems: 'center', gap: 2 }}>
          <Slider
            aria-label={label}
            disabled={disabled}
            max={100}
            min={0}
            onChange={(event, newValue) => setSliderValue(newValue)}
            onChangeCommitted={(event, newValue) => onChange(newValue)}
            step={5}
            value={sliderValue}
            valueLabelDisplay="auto"
          />
          <Typography sx={{ minWidth: '3em', textAlign: 'right' }}>{`${sliderValue}%`}</Typography>
        </Box>
      }
      {!isSet &&
        <FormHelperText sx={{ marginTop: 0 }}>
          {t(`settings.box.items.${item.id}.unset`)}
        </FormHelperText>
      }
    </>
  );
};

const SettingItem = ({ item, value, choices, restart, onChange, disabled }) => {
  const { t, i18n } = useTranslation();
  const label = t(`settings.box.items.${item.id}.label`);
  const help = t(`settings.box.items.${item.id}.help`, { defaultValue: '' });

  let control;
  if (item.type === 'volume') {
    control = (
      <VolumeSetting
        disabled={disabled}
        item={item}
        label={label}
        onChange={onChange}
        value={value}
      />
    );
  }
  else if (item.type === 'switch') {
    control = (
      <FormControlLabel
        control={
          <Switch
            checked={value === true}
            disabled={disabled}
            onChange={event => onChange(event.target.checked)}
          />
        }
        label={label}
      />
    );
  }
  else {
    control = (
      <TextField
        disabled={disabled}
        fullWidth
        label={label}
        onChange={event => onChange(event.target.value)}
        select
        size="small"
        sx={{ marginTop: 1 }}
        value={choices.includes(value) ? value : ''}
      >
        {choices.map(choice => (
          <MenuItem key={choice} value={choice}>
            {item.type === 'language'
              ? languageName(choice, i18n.language)
              : t(`settings.box.items.${item.id}.choices.${choice}`)}
          </MenuItem>
        ))}
      </TextField>
    );
  }

  return (
    <Box sx={{ marginBottom: 1.5 }}>
      {control}
      {(help || restart) &&
        <FormHelperText sx={{ marginTop: 0 }}>
          {[help, restart && t('settings.box.after-restart')].filter(Boolean).join(' ')}
        </FormHelperText>
      }
    </Box>
  );
};

const SettingsBox = () => {
  const { t } = useTranslation();
  const [settings, setSettings] = useState(null);
  const [hasError, setHasError] = useState(false);
  const [saving, setSaving] = useState(null);
  const [restarting, setRestarting] = useState(false);

  const [loadCount, setLoadCount] = useState(0);

  useEffect(() => {
    let isCurrent = true;
    (async () => {
      const { result, error } = await request('getBoxSettings');
      if (!isCurrent) return;
      setHasError(Boolean(error || !result?.values));
      if (result?.values) setSettings(result);
    })();
    return () => {
      isCurrent = false;
    };
  }, [loadCount]);

  // After a restart the event socket goes offline and comes back: then read the
  // settings again, the restarted Jukebox has no pending changes any more.
  useEffect(() => {
    if (!restarting) return undefined;
    let wentOffline = false;
    const finish = () => {
      setRestarting(false);
      setLoadCount(count => count + 1);
    };
    const unsubscribe = subscribeAppStatus(({ connection }) => {
      if (connection === 'offline') wentOffline = true;
      else if (connection === 'online' && wentOffline) finish();
    });
    const timeout = setTimeout(finish, RESTART_TIMEOUT_MS);
    return () => {
      unsubscribe();
      clearTimeout(timeout);
    };
  }, [restarting]);

  const changeSetting = async (key, value) => {
    const previous = settings.values[key];
    setSettings(current => ({ ...current, values: { ...current.values, [key]: value } }));
    setSaving(key);
    const { result, error } = await request('setBoxSetting', { key, value });
    setSaving(null);
    setSettings(current => {
      if (error) {
        return { ...current, values: { ...current.values, [key]: previous } };
      }
      const pending = new Set(current.restart_required);
      if (result?.restart_required) pending.add(key);
      return {
        ...current,
        values: { ...current.values, [key]: result?.value ?? value },
        restart_required: [...pending],
      };
    });
  };

  const restartJukebox = async () => {
    setRestarting(true);
    const { error } = await request('restartService');
    if (error) setRestarting(false);
  };

  return (
    <Card>
      <CardHeader
        title={t('settings.box.title')}
        subheader={t('settings.box.description')}
      />
      <Divider />
      <CardContent>
        {hasError &&
          <Alert severity="error">{t('settings.box.error')}</Alert>
        }
        {!settings && !hasError && <CircularProgress />}
        {settings?.restart_required?.length > 0 &&
          <Alert
            severity="warning"
            sx={{ marginBottom: 2 }}
            action={
              <Button color="inherit" disabled={restarting} onClick={restartJukebox} size="small">
                {t('settings.box.restart')}
              </Button>
            }
          >
            {t(restarting ? 'settings.box.restarting' : 'settings.box.restart-required')}
          </Alert>
        }
        {settings && SECTIONS.map(section => (
          <Box component="section" key={section.id} sx={{ marginBottom: 2 }}>
            <Typography variant="subtitle1" component="h3" sx={{ fontWeight: 500, marginBottom: 0.5 }}>
              {t(`settings.box.sections.${section.id}`)}
            </Typography>
            {section.items.filter(item => item.key in settings.values).map(item => (
              <SettingItem
                choices={settings.choices?.[item.key] || []}
                disabled={saving === item.key || restarting}
                item={item}
                key={item.key}
                onChange={value => changeSetting(item.key, value)}
                restart={settings.restart?.includes(item.key)}
                value={settings.values[item.key]}
              />
            ))}
          </Box>
        ))}
      </CardContent>
    </Card>
  );
};

export default SettingsBox;
