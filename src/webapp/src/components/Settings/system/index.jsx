import { useCallback, useEffect, useRef, useState } from 'react';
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
  Grid,
  Stack,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableRow,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from '@mui/material';

import Header from '../../Header';
import request from '../../../utils/request';

const LOG_LINES = 300;

export const formatDuration = (seconds) => {
  if (seconds === null || seconds === undefined) return null;
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return [
    days && `${days} d`,
    (days || hours) && `${hours} h`,
    `${minutes} min`,
  ].filter(Boolean).join(' ');
};

const formatMegabytes = bytes => `${Math.round(bytes / (1024 * 1024))} MB`;

const InfoRows = ({ info, throttled }) => {
  const { t, i18n } = useTranslation();
  const startedAt = info.jukebox_start
    ? new Date(info.jukebox_start * 1000).toLocaleString(i18n.language)
    : null;

  const rows = [
    ['model', info.model],
    ['os', info.os],
    ['kernel', info.kernel],
    ['hostname', info.hostname],
    ['version', info.version],
    ['git', info.git],
    ['python', info.python],
    ['uptime', formatDuration(info.uptime_sec)],
    ['jukebox-start', startedAt],
    ['memory', info.memory && (info.memory.available
      ? t('settings.system.info.memory-value', {
        available: formatMegabytes(info.memory.available),
        total: formatMegabytes(info.memory.total),
      })
      : formatMegabytes(info.memory.total))],
    ['load', info.load?.map(value => value.toFixed(2)).join(' / ')],
    ['power', throttled],
  ].filter(([, value]) => value);

  return (
    <Table size="small" aria-label={t('settings.system.info.title')}>
      <TableBody>
        {rows.map(([key, value]) => (
          <TableRow key={key}>
            <TableCell component="th" scope="row" sx={{ paddingLeft: 0, whiteSpace: 'nowrap', verticalAlign: 'top' }}>
              {t(`settings.system.info.${key}`)}
            </TableCell>
            <TableCell sx={{ paddingRight: 0, overflowWrap: 'anywhere' }}>{value}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
};

const SystemInfo = () => {
  const { t } = useTranslation();
  const [info, setInfo] = useState(null);
  const [throttled, setThrottled] = useState(null);
  const [hasError, setHasError] = useState(false);

  useEffect(() => {
    let isCurrent = true;
    (async () => {
      const { result, error } = await request('getSystemInfo');
      if (!isCurrent) return;
      if (error || !result) setHasError(true);
      else setInfo(result);
    })();
    (async () => {
      const { result } = await request('getThrottled');
      if (isCurrent && typeof result === 'string' && result !== 'Not available') setThrottled(result);
    })();
    return () => {
      isCurrent = false;
    };
  }, []);

  const failed = Object.keys(info?.plugins_failed || {});

  return (
    <Card>
      <CardHeader title={t('settings.system.info.title')} />
      <Divider />
      <CardContent>
        {hasError && <Alert severity="error">{t('settings.system.info.error')}</Alert>}
        {!info && !hasError && <CircularProgress />}
        {failed.length > 0 &&
          <Alert severity="warning" sx={{ marginBottom: 2 }}>
            {t('settings.system.info.plugins-failed', { plugins: failed.join(', ') })}
          </Alert>
        }
        {info && <InfoRows info={info} throttled={throttled} />}
      </CardContent>
    </Card>
  );
};

const DebugLogging = ({ onChange }) => {
  const { t } = useTranslation();
  const [enabled, setEnabled] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let isCurrent = true;
    request('getDebugLogging').then(({ result }) => {
      if (isCurrent && typeof result === 'boolean') setEnabled(result);
    });
    return () => {
      isCurrent = false;
    };
  }, []);

  const toggle = async (event) => {
    const { checked } = event.target;
    setSaving(true);
    const { result, error } = await request('setDebugLogging', { enabled: checked });
    setSaving(false);
    if (!error) {
      setEnabled(typeof result === 'boolean' ? result : checked);
      onChange();
    }
  };

  if (enabled === null) return null;

  return (
    <Box sx={{ marginBottom: 2 }}>
      <FormControlLabel
        control={<Switch checked={enabled} disabled={saving} onChange={toggle} />}
        label={t('settings.system.log.debug')}
      />
      <FormHelperText sx={{ marginTop: 0 }}>{t('settings.system.log.debug-help')}</FormHelperText>
    </Box>
  );
};

const LogView = () => {
  const { t } = useTranslation();
  const [log, setLog] = useState('app');
  const [tail, setTail] = useState(null);
  const [hasError, setHasError] = useState(false);
  const [filter, setFilter] = useState('');
  const [copied, setCopied] = useState(false);
  const [loadCount, setLoadCount] = useState(0);
  const boxRef = useRef(null);

  const reload = useCallback(() => setLoadCount(count => count + 1), []);

  useEffect(() => {
    let isCurrent = true;
    setTail(null);
    setHasError(false);
    (async () => {
      const { result, error } = await request('getLogTail', { log, lines: LOG_LINES });
      if (!isCurrent) return;
      if (error || !Array.isArray(result?.lines)) setHasError(true);
      else setTail(result);
    })();
    return () => {
      isCurrent = false;
    };
  }, [log, loadCount]);

  const needle = filter.trim().toLowerCase();
  const lines = (tail?.lines || []).filter(line => !needle || line.toLowerCase().includes(needle));

  useEffect(() => {
    // Newest lines are at the end
    if (boxRef.current) boxRef.current.scrollTop = boxRef.current.scrollHeight;
  }, [tail, filter]);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(lines.join('\n'));
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
    catch {
      setCopied(false);
    }
  };

  return (
    <Card>
      <CardHeader title={t('settings.system.log.title')} />
      <Divider />
      <CardContent>
        <DebugLogging onChange={reload} />
        <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', alignItems: 'center', rowGap: 1, marginBottom: 1 }}>
          <ToggleButtonGroup
            aria-label={t('settings.system.log.title')}
            exclusive
            onChange={(event, value) => value && setLog(value)}
            size="small"
            value={log}
          >
            <ToggleButton value="app">{t('settings.system.log.app')}</ToggleButton>
            <ToggleButton value="errors">{t('settings.system.log.errors')}</ToggleButton>
          </ToggleButtonGroup>
          <Button onClick={reload} size="small">{t('settings.system.log.refresh')}</Button>
          <Button disabled={!lines.length || !navigator.clipboard} onClick={copy} size="small">
            {t(copied ? 'settings.system.log.copied' : 'settings.system.log.copy')}
          </Button>
          {tail?.file &&
            <Button
              component="a"
              href={`/api/v1/logs/${tail.file}`}
              rel="noopener"
              size="small"
              target="_blank"
            >
              {t('settings.system.log.full')}
            </Button>
          }
        </Stack>
        <TextField
          fullWidth
          label={t('settings.system.log.filter')}
          onChange={event => setFilter(event.target.value)}
          size="small"
          sx={{ marginBottom: 1 }}
          value={filter}
        />
        {hasError && <Alert severity="error">{t('settings.system.log.error')}</Alert>}
        {!tail && !hasError && <CircularProgress />}
        {tail && tail.file === null &&
          <Alert severity="info">{t('settings.system.log.no-file')}</Alert>
        }
        {tail && tail.file !== null &&
          <>
            <Typography variant="caption" component="p" sx={{ marginBottom: 0.5 }}>
              {t(tail.truncated ? 'settings.system.log.last-lines' : 'settings.system.log.all-lines', {
                count: tail.lines.length,
                file: tail.file,
              })}
            </Typography>
            <Box
              aria-label={t('settings.system.log.content')}
              component="pre"
              ref={boxRef}
              role="log"
              sx={{
                backgroundColor: 'action.hover',
                borderRadius: 1,
                fontFamily: 'monospace',
                fontSize: '0.75rem',
                margin: 0,
                maxHeight: '60vh',
                overflow: 'auto',
                padding: 1,
                whiteSpace: 'pre-wrap',
                wordBreak: 'break-word',
              }}
            >
              {lines.length ? lines.join('\n') : t('settings.system.log.empty')}
            </Box>
          </>
        }
      </CardContent>
    </Card>
  );
};

const SettingsSystem = () => {
  const { t } = useTranslation();

  return (
    <Grid container sx={{ flexDirection: 'column', padding: '10px', gap: 1 }}>
      <Header title={t('settings.system.title')} backLink="/settings" />
      <SystemInfo />
      <LogView />
    </Grid>
  );
};

export default SettingsSystem;
