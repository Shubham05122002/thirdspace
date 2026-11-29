import { useState } from 'react';
import { CircleAlert } from 'lucide-react';
import { apiFetch } from '../api';
import { useMe } from '../lib/meContext';
import Card from '../components/ui/Card';
import Input from '../components/ui/Input';
import Button from '../components/ui/Button';

const PATTERN = /^[a-z0-9][a-z0-9_.]{2,19}$/;

export default function ChooseUsername() {
  const { refreshMe } = useMe();
  const [value, setValue] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const name = value.trim().toLowerCase();
  const valid = PATTERN.test(name);

  const submit = async (e) => {
    e.preventDefault();
    if (!valid || submitting) return;
    setSubmitting(true);
    setError('');
    try {
      await apiFetch('/me/username', { method: 'PUT', body: JSON.stringify({ username: name }) });
      await refreshMe(); // once the username exists, this route redirects to the feed
    } catch (err) {
      setError(err.message);
    }
    setSubmitting(false);
  };

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-md flex-col gap-7 px-7 py-14">
      <header className="flex flex-col gap-2">
        <h1 className="font-display text-3xl font-bold tracking-tight">Pick a username</h1>
        <p className="text-muted">
          This is the name other people see. It replaces your email everywhere, so choose something you’re
          comfortable sharing with neighbours.
        </p>
      </header>

      <Card>
        <form onSubmit={submit} className="flex flex-col gap-4">
          <Input
            label="Username"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder="e.g. trail_maya"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            maxLength={20}
          />
          <p className={`text-xs ${value && !valid ? 'text-accent-strong' : 'text-muted'}`}>
            3 to 20 characters: letters, numbers, dots and underscores. You can change it later.
          </p>

          {error && (
            <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
              <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
              {error}
            </p>
          )}

          <Button type="submit" disabled={!valid || submitting} className="w-full">
            {submitting ? 'Saving…' : 'Continue'}
          </Button>
        </form>
      </Card>
    </main>
  );
}