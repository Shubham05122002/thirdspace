import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const { authState } = vi.hoisted(() => ({ authState: { user: null } }));

vi.mock('./firebase', () => ({
  auth: {
    get currentUser() {
      return authState.user;
    },
  },
}));

import { apiFetch } from './api';

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  };
}

describe('apiFetch', () => {
  beforeEach(() => {
    authState.user = null;
    vi.stubGlobal('fetch', vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('attaches a Firebase ID token and preserves caller options and headers', async () => {
    authState.user = { getIdToken: vi.fn().mockResolvedValue('test-id-token') };
    fetch.mockResolvedValue(jsonResponse({ saved: true }));

    const result = await apiFetch('/me/location', {
      method: 'PUT',
      headers: { 'X-Request-Id': 'request-123' },
      body: JSON.stringify({ lat: 12.9, lng: 77.5 }),
    });

    expect(result).toEqual({ saved: true });
    expect(fetch).toHaveBeenCalledWith(
      expect.stringMatching(/\/me\/location$/),
      expect.objectContaining({
        method: 'PUT',
        body: JSON.stringify({ lat: 12.9, lng: 77.5 }),
        headers: expect.objectContaining({
          'Content-Type': 'application/json',
          Authorization: 'Bearer test-id-token',
          'X-Request-Id': 'request-123',
        }),
      }),
    );
  });

  it('does not send an Authorization header when no user is signed in', async () => {
    fetch.mockResolvedValue(jsonResponse({ onboarded: false }));

    await expect(apiFetch('/me/profile')).resolves.toEqual({ onboarded: false });

    const [, options] = fetch.mock.calls[0];
    expect(options.headers.Authorization).toBeUndefined();
    expect(options.headers['Content-Type']).toBe('application/json');
  });

  it('converts an API error detail into an Error with the HTTP status', async () => {
    fetch.mockResolvedValue(jsonResponse({ detail: 'Complete onboarding first' }, 403));

    await expect(apiFetch('/posts')).rejects.toMatchObject({
      message: 'Complete onboarding first',
      status: 403,
    });
  });

  it('uses a generic message when the error response is not JSON', async () => {
    fetch.mockResolvedValue({
      ok: false,
      status: 502,
      json: vi.fn().mockRejectedValue(new Error('invalid JSON')),
    });

    await expect(apiFetch('/posts')).rejects.toMatchObject({
      message: 'Request failed',
      status: 502,
    });
  });

  it('does not call fetch when Firebase cannot provide an ID token', async () => {
    authState.user = { getIdToken: vi.fn().mockRejectedValue(new Error('offline')) };

    await expect(apiFetch('/me/profile')).rejects.toThrow(
      'Could not verify your login. Check your connection.',
    );
    expect(fetch).not.toHaveBeenCalled();
  });
});
