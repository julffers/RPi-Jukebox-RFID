import { Suspense } from 'react';

import Box from '@mui/material/Box';
import CircularProgress from '@mui/material/CircularProgress';
import Grid from '@mui/material/Grid';

import AppSettingsProvider from './context/appsettings';
import AuthGate from './components/Auth';
import PubSubProvider from './context/pubsub';
import PlayerProvider from './context/player';
import AppStatus from './components/Status';
import Router from './router';

function App() {
  return (
    <PubSubProvider>
      <PlayerProvider>
        <AppSettingsProvider>
          <Grid
            container
            id="routes"
            sx={{
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <Router />
          </Grid>
          <AppStatus />
        </AppSettingsProvider>
      </PlayerProvider>
    </PubSubProvider>
  );
}

// here app catches the suspense from page in case translations are not yet loaded
export default function WrappedApp() {
  return (
    <Suspense fallback={
      <Box
        sx={{
          alignItems: 'center',
          display: 'flex',
          justifyContent: 'center',
          minHeight: '100vh',
        }}
      >
        <CircularProgress aria-label="Loading page" />
      </Box>
    }>
      <AuthGate>
        <App />
      </AuthGate>
    </Suspense>
  );
}
