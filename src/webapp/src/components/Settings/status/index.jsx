import { useTranslation } from 'react-i18next';

import { Link } from 'react-router-dom';

import {
  Button,
  Card,
  CardActions,
  CardContent,
  CardHeader,
  Divider,
  Grid,
  List,
} from '@mui/material';

import StatusBattery from './battery';
import StatusCpuTemp from './cpu-temp';
import StatusDiskUsage from './disk-usage';
import StatusIpAddress from './ip-address';
import StatusVersion from './version';

const SettingsStatus = () => {
  const { t } = useTranslation();

  return (
    <Card>
      <CardHeader title={t('settings.status.title')} />
      <Divider />
      <CardContent>
        <Grid container>
          <Grid size={12}>
            <List>
              <StatusVersion />
              <StatusBattery />
              <StatusDiskUsage />
              <StatusIpAddress />
              <StatusCpuTemp />
            </List>
          </Grid>
        </Grid>
      </CardContent>
      <CardActions sx={{ justifyContent: 'flex-end' }}>
        <Button component={Link} nativeButton={false} to="/settings/system" size="small">
          {t('settings.status.system-link')}
        </Button>
      </CardActions>
    </Card>
  );
}

export default SettingsStatus;
