import { useCallback, useEffect, useState } from 'react';
import { apiFetch } from '../api';
import { useToast } from '../lib/toastContext';
import Card from './ui/Card';
import Button from './ui/Button';
import Skeleton from './ui/Skeleton';

export default function HiddenPeople() {
  const toast = useToast();
  const [people, setPeople] = useState(null); // null = still loading
  const [error, setError] = useState(false);

  const load = useCallback(async () => {
    setError(false);
    try {
      const data = await apiFetch('/me/hidden');
      setPeople(data.hidden);
    } catch {
      setError(true);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const unhide = async (person) => {
    try {
      await apiFetch(`/me/hidden/${person.userId}`, { method: 'DELETE' });
      setPeople((prev) => prev.filter((p) => p.userId !== person.userId));
      toast.success(`${person.displayName} can appear in Nearby again.`);
    } catch (err) {
      toast.error(err.message || 'Could not unhide this person.');
    }
  };

  return (
    <Card className="flex flex-col gap-4 p-5">
      <div>
        <h2 className="font-display text-xl font-semibold">Hidden from Nearby</h2>
        <p className="mt-1 text-sm text-muted">
          People you marked “Not interested”. They aren’t told, and you can still see them elsewhere.
        </p>
      </div>

      {error && (
        <div className="flex flex-col items-start gap-3">
          <p role="alert" className="text-sm text-error-ink">Could not load this list.</p>
          <Button variant="ghost" onClick={load}>Try again</Button>
        </div>
      )}

      {!error && people === null && <Skeleton className="h-16" />}

      {!error && people?.length === 0 && (
        <p className="text-sm text-muted">You haven’t hidden anyone.</p>
      )}

      {!error && people?.length > 0 && (
        <ul className="flex flex-col gap-2">
          {people.map((p) => (
            <li key={p.userId} className="flex items-center justify-between gap-3">
              <span className="truncate font-medium">{p.displayName}</span>
              <Button variant="ghost" className="h-9! px-3 text-sm" onClick={() => unhide(p)}>
                Unhide
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}