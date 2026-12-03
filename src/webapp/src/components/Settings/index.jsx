
import { Grid } from '@mui/material';
import { Route, Routes } from 'react-router-dom';

import SettingsAccess from './access';
import SettingsAudio from './audio/index';
import SettingsAutoHotspot from './autohotspot';
import SettingsBox from './box/index';
import SettingsGeneral from './general';
import SettingsSecondSwipe from './secondswipe';
import SettingsSpotify from './spotify';
import SettingsStatus from './status/index';
import SettingsTimers from './timers/index';
import SettingsWifi from './wifi/index';
import SystemControls from './systemcontrols';
import SettingsSystem from './system/index';

import { useTheme } from '@mui/material/styles';

const SettingsOverview = () => {
  const theme = useTheme();
  const spacer = { marginBottom: theme.spacing(1) }

  return (
    <Grid
      container
      id="settings"
      sx={{
        '& > :not(:last-child)': spacer,
        flexDirection: 'column',
        padding: '10px',
      }}
    >
      <Grid>
        <SettingsStatus />
      </Grid>
      <Grid>
        <SettingsGeneral />
      </Grid>
      <Grid>
        <SettingsTimers />
      </Grid>
      <Grid>
        <SettingsAudio />
      </Grid>
      <Grid>
        <SettingsSpotify />
      </Grid>
      <Grid>
        <SystemControls />
      </Grid>
      <Grid>
        <SettingsSecondSwipe />
      </Grid>
      <Grid>
        <SettingsBox />
      </Grid>
      <Grid>
        <SettingsWifi />
      </Grid>
      <Grid>
        <SettingsAutoHotspot />
      </Grid>
      <Grid>
        <SettingsAccess />
      </Grid>
    </Grid>
  );
};

const Settings = () => (
  <Routes>
    <Route index element={<SettingsOverview />} />
    <Route path="system" element={<SettingsSystem />} />
  </Routes>
);

export default Settings;
