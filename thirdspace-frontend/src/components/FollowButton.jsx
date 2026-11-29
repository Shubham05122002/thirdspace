import { useState } from 'react';
import { apiFetch } from '../api';
import Button from './ui/Button';

export default function FollowButton({ userId, following, onChange }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const toggle = async () => {
    setBusy(true);
    setError('');
    try {
      const result = await apiFetch(`/users/${userId}/follow`, {
        method: following ? 'DELETE' : 'PUT',
      });
      onChange(result);
    } catch (err) {
      setError(err instanceof TypeError ? 'Could not reach the server.' : err.message);
    }
    setBusy(false);
  };

  return (
    <div className="flex flex-col items-start gap-1">
      <Button
        variant={following ? 'ghost' : 'primary'}
        disabled={busy}
        onClick={toggle}
        aria-pressed={following}
        className="h-10! px-4 text-sm"
      >
        {following ? 'Following' : 'Follow'}
      </Button>
      {error && <span role="alert" className="text-xs text-error-ink">{error}</span>}
    </div>
  );
}