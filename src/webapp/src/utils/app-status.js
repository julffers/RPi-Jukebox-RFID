// Connection state of the event socket and failed actions, shown app-wide
// (see components/Status). A tiny store without React, so the socket and
// request code can report to it.

const listeners = new Set();

let state = {
  // 'connecting' until the event socket opened once, then 'online' or 'offline'
  connection: 'connecting',
  // Last failed action: { id, command, message }
  error: null,
  // Counts the requests the backend refused for a missing login (access protection)
  authRequired: 0,
};
let errorId = 0;

const notify = () => listeners.forEach((listener) => listener(state));

const setState = (changes) => {
  state = { ...state, ...changes };
  notify();
};

export const getAppStatus = () => state;

export const subscribeAppStatus = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export const reportConnection = (online) => {
  const connection = online ? 'online' : 'offline';
  if (state.connection !== connection) setState({ connection });
};

// Commands that only read data. Their callers show loading errors in place,
// a failure is not reported as failed action.
const READ_COMMAND = /^(get|list)|List$|^library|^directoryTree|^playerstatus$|^songList$/;

export const isReadCommand = (command) => READ_COMMAND.test(command);

export const reportError = (command, error) => {
  if (isReadCommand(command)) return;
  errorId += 1;
  const message = typeof error === 'string' ? error : (error?.message || String(error));
  setState({ error: { id: errorId, command, message } });
};

// The backend answered 401: the session ended or the password changed
export const reportAuthRequired = () => {
  setState({ authRequired: state.authRequired + 1 });
};

export const clearError = () => {
  if (state.error) setState({ error: null });
};

// Only for tests
export const resetAppStatus = () => {
  state = { connection: 'connecting', error: null, authRequired: 0 };
  notify();
};
