// Production configuration of the frontend (items 2 and 5).
//
// `it.fails(...)` marks work that is not done yet. When you finish the item the test
// starts passing, vitest reports it as a failure, and that is your cue to change
// `it.fails` to `it`.
import { afterEach, describe, expect, it, vi } from 'vitest';

const FIREBASE_VARS = {
  VITE_FIREBASE_API_KEY: 'test-api-key',
  VITE_FIREBASE_AUTH_DOMAIN: 'test.firebaseapp.com',
  VITE_FIREBASE_PROJECT_ID: 'test-project',
  VITE_FIREBASE_STORAGE_BUCKET: 'test.appspot.com',
  VITE_FIREBASE_MESSAGING_SENDER_ID: '123456789',
  VITE_FIREBASE_APP_ID: '1:123456789:web:abc',
};

function setEnv({ production = false, apiUrl = '', firebase = FIREBASE_VARS } = {}) {
  vi.stubEnv('PROD', production);
  vi.stubEnv('DEV', !production);
  vi.stubEnv('VITE_API_URL', apiUrl);
  for (const [name, value] of Object.entries(firebase)) vi.stubEnv(name, value);
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
  vi.resetModules();
});

// --------------------------------------------------------------------------- api.js

describe('API_URL', () => {
  async function loadApi() {
    vi.resetModules();
    vi.doMock('./firebase', () => ({ auth: { currentUser: null } }));
    return import('./api');
  }

  it('falls back to the local backend while developing', async () => {
    setEnv({ production: false, apiUrl: '' });
    const { API_URL } = await loadApi();
    expect(API_URL).toBe('http://localhost:8000');
  });

  it('uses VITE_API_URL when it is set', async () => {
    setEnv({ production: true, apiUrl: 'https://api.example.com' });
    const { API_URL } = await loadApi();
    expect(API_URL).toBe('https://api.example.com');
  });

  // item 5
  it.fails('refuses to build a production app without VITE_API_URL', async () => {
    setEnv({ production: true, apiUrl: '' });
    await expect(loadApi()).rejects.toThrow(/VITE_API_URL/);
  });

  // item 5: a plain http backend is blocked by the browser when the site is https
  it.fails('refuses a non-https API url in production', async () => {
    setEnv({ production: true, apiUrl: 'http://api.example.com' });
    await expect(loadApi()).rejects.toThrow(/https/i);
  });

  // smaller item: apiFetch builds `${API_URL}${path}`, so a trailing slash gives "//posts"
  it.fails('removes a trailing slash from VITE_API_URL', async () => {
    setEnv({ production: true, apiUrl: 'https://api.example.com/' });
    const { API_URL } = await loadApi();
    expect(API_URL).toBe('https://api.example.com');
  });
});

// --------------------------------------------------------------------------- firebase.js

describe('firebase setup', () => {
  async function loadFirebase() {
    vi.resetModules();
    vi.doUnmock('./firebase'); // the api tests above replace it with a fake
    const initializeApp = vi.fn(() => ({ name: 'app' }));
    vi.doMock('firebase/app', () => ({ initializeApp }));
    vi.doMock('firebase/auth', () => ({ getAuth: vi.fn(() => ({ name: 'auth' })) }));
    vi.doMock('firebase/firestore', () => ({ getFirestore: vi.fn(() => ({ name: 'db' })) }));
    const module = await import('./firebase');
    return { module, initializeApp };
  }

  it('initialises firebase with the values from the environment', async () => {
    setEnv({ production: false });
    const { initializeApp } = await loadFirebase();
    expect(initializeApp).toHaveBeenCalledTimes(1);
    expect(initializeApp).toHaveBeenCalledWith(
      expect.objectContaining({
        apiKey: 'test-api-key',
        projectId: 'test-project',
        appId: '1:123456789:web:abc',
      }),
    );
  });

  // item 2
  it.fails('does not print the firebase config to the console', async () => {
    setEnv({ production: true, apiUrl: 'https://api.example.com' });
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    await loadFirebase();
    expect(log).not.toHaveBeenCalled();
  });

  // item 5
  it.fails('refuses to build a production app with a missing firebase variable', async () => {
    setEnv({
      production: true,
      apiUrl: 'https://api.example.com',
      firebase: { ...FIREBASE_VARS, VITE_FIREBASE_API_KEY: '' },
    });
    vi.spyOn(console, 'log').mockImplementation(() => {});
    await expect(loadFirebase()).rejects.toThrow(/VITE_FIREBASE_API_KEY/);
  });
});
