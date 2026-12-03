// Access protection of the Web App (see src/jukebox/jukebox/api/access.py)
const AUTH_ENDPOINT = '/api/v1/auth';

class AuthApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'AuthApiError';
    this.status = status;
  }
}

const authRequest = async (path = '', options = {}) => {
  const response = await fetch(`${AUTH_ENDPOINT}${path}`, {
    credentials: 'same-origin',
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  });
  let data = {};
  try {
    data = await response.json();
  }
  catch {
    // Errors without a JSON body get the generic message below
  }
  if (!response.ok) {
    throw new AuthApiError(
      data?.error?.message || `Request failed with status ${response.status}.`,
      response.status,
    );
  }
  return data;
};

// { enabled, authenticated }
const getAuthState = () => authRequest();

const login = password => authRequest('/login', {
  method: 'POST',
  body: JSON.stringify({ password }),
});

const logout = () => authRequest('/logout', { method: 'POST', body: '{}' });

const setPassword = password => authRequest('/password', {
  method: 'PUT',
  body: JSON.stringify({ password }),
});

const removePassword = () => authRequest('/password', { method: 'DELETE' });

export {
  AuthApiError,
  getAuthState,
  login,
  logout,
  removePassword,
  setPassword,
};
