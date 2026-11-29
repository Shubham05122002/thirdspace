import { useEffect } from 'react';
import { apiFetch } from '../api';
import { syncLocation, useLocationPermission } from '../lib/useLocationReady';

// Runs for the whole session. While your browser allows location it keeps your
// position fresh. While the browser blocks it, it removes your saved position,
// so you can't be found in Nearby.
export default function LocationWatcher() {
  const permission = useLocationPermission();

  useEffect(() => {
    if (permission === 'denied') {
      apiFetch('/me/location', { method: 'DELETE' }).catch(() => {});
      return undefined;
    }
    if (permission !== 'granted') return undefined;

    syncLocation().catch(() => {});
    const onVisible = () => {
      if (!document.hidden) syncLocation().catch(() => {});
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [permission]);

  return null;
}