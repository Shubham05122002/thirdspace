import { useCallback, useEffect, useState } from 'react';
import { apiFetch } from '../api';

const SYNC_EVERY_MS = 5 * 60 * 1000;
let lastSync = 0;
let inflight = null;

export function getPosition() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error('Location is not supported by this browser.'));
      return;
    }
    navigator.geolocation.getCurrentPosition(resolve, reject, { timeout: 10000 });
  });
}

// Saves your current position on the server. Skips it if that was done in the
// last 5 minutes, unless forced. Several callers share one request.
export function syncLocation(force = false) {
  if (inflight) return inflight;
  if (!force && Date.now() - lastSync < SYNC_EVERY_MS) return Promise.resolve();

  const run = (async () => {
    const pos = await getPosition();
    await apiFetch('/me/location', {
      method: 'PUT',
      body: JSON.stringify({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
    });
    lastSync = Date.now();
  })();

  inflight = run.finally(() => {
    inflight = null;
  });
  return inflight;
}

// 'checking' | 'granted' | 'prompt' | 'denied' | 'unsupported'. Follows changes made in the browser's settings.
export function useLocationPermission() {
  const [permission, setPermission] = useState('checking');

  useEffect(() => {
    if (!navigator.permissions?.query) {
      setPermission('unsupported');
      return undefined;
    }

    let cancelled = false;
    let status = null;
    navigator.permissions
      .query({ name: 'geolocation' })
      .then((s) => {
        if (cancelled) return;
        status = s;
        setPermission(s.state);
        s.onchange = () => setPermission(s.state);
      })
      .catch(() => {
        if (!cancelled) setPermission('unsupported');
      });

    return () => {
      cancelled = true;
      if (status) status.onchange = null;
    };
  }, []);

  return permission;
}

// Decides whether screens that need your location can load.
// phase: 'checking' | 'ready' | 'needs' | 'denied' | 'paused'
export function useLocationReady(enabled = true) {
  const permission = useLocationPermission();
  const [phase, setPhase] = useState('checking');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!enabled) return undefined;
    let cancelled = false;

    if (permission === 'checking') {
      setPhase('checking');
    } else if (permission === 'unsupported') {
      setPhase('ready'); // can't tell, so let the server decide
    } else if (permission === 'denied') {
      setPhase('denied');
    } else if (permission === 'prompt') {
      setPhase('needs');
    } else {
      setPhase('checking');
      syncLocation()
        .then(() => {
          if (!cancelled) setPhase('ready');
        })
        .catch((err) => {
          if (cancelled) return;
          // Paused in Settings, or the position just couldn't be read this time
          setPhase(err.status === 403 ? 'paused' : 'ready');
        });
    }

    return () => {
      cancelled = true;
    };
  }, [permission, enabled]);

  const request = useCallback(async () => {
    setBusy(true);
    setError('');
    try {
      await syncLocation(true);
      setPhase('ready');
    } catch (err) {
      if (err.status === 403) setPhase('paused');
      else if (err.code === 1) setPhase('denied');
      else setError(err.message || 'Could not get your location. Try again.');
    }
    setBusy(false);
  }, []);

  return { phase, error, busy, request };
}