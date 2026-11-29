import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CircleAlert } from 'lucide-react';
import {
  EmailAuthProvider,
  deleteUser,
  reauthenticateWithCredential,
  updatePassword,
  verifyBeforeUpdateEmail,
} from 'firebase/auth';
import { auth } from '../firebase';
import { apiFetch } from '../api';
import { deleteChatDb } from '../lib/chatDb';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import Skeleton from '../components/ui/Skeleton';
import HiddenPeople from '../components/HiddenPeople';

const AUTH_ERRORS = {
  'auth/invalid-credential': 'That password is incorrect.',
  'auth/wrong-password': 'That password is incorrect.',
  'auth/weak-password': 'The new password should be at least 6 characters.',
  'auth/invalid-email': 'That email address does not look right.',
  'auth/email-already-in-use': 'That email address is already used by another account.',
  'auth/requires-recent-login': 'For your security, log out and back in, then try again.',
  'auth/too-many-requests': 'Too many attempts. Please wait a few minutes and try again.',
  'auth/network-request-failed': 'Network problem. Check your connection and try again.',
};

const authMessage = (err) =>
  AUTH_ERRORS[err.code] || err.message || 'Something went wrong. Please try again.';

const POLICIES = [
  {
    key: 'everyone',
    label: 'Everyone',
    hint: 'People you don’t follow can send a message request, which you accept or block.',
  },
  {
    key: 'following',
    label: 'People I follow',
    hint: 'Only people you follow can start a chat. Everyone else is told you aren’t accepting messages.',
  },
  {
    key: 'nobody',
    label: 'No one new',
    hint: 'Only people you’ve already accepted can message you.',
  },
];

async function reauthenticate(password) {
  const user = auth.currentUser;
  await reauthenticateWithCredential(user, EmailAuthProvider.credential(user.email, password));
  return user;
}

function Notice({ kind, children }) {
  if (!children) return null;
  const isError = kind === 'error';
  return (
    <p
      role={isError ? 'alert' : 'status'}
      className={`flex gap-2 rounded-xl px-3 py-2 text-sm ${
        isError ? 'bg-error-bg text-error-ink' : 'bg-primary-soft text-primary-ink'
      }`}
    >
      {isError && <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />}
      {children}
    </p>
  );
}

function PasswordForm() {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState('');

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setDone('');
    try {
      const user = await reauthenticate(current);
      await updatePassword(user, next);
      setCurrent('');
      setNext('');
      setDone('Password changed.');
    } catch (err) {
      setError(authMessage(err));
    }
    setBusy(false);
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <h3 className="font-semibold">Change password</h3>
      <Input
        label="Current password"
        type="password"
        value={current}
        onChange={(e) => setCurrent(e.target.value)}
        autoComplete="current-password"
        required
      />
      <Input
        label="New password"
        type="password"
        value={next}
        onChange={(e) => setNext(e.target.value)}
        autoComplete="new-password"
        minLength={6}
        required
      />
      <Notice kind="error">{error}</Notice>
      <Notice kind="ok">{done}</Notice>
      <Button type="submit" variant="ghost" disabled={busy || !current || next.length < 6} className="self-start">
        {busy ? 'Saving…' : 'Change password'}
      </Button>
    </form>
  );
}

function EmailForm() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState('');

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setDone('');
    try {
      const user = await reauthenticate(password);
      await verifyBeforeUpdateEmail(user, email.trim());
      setPassword('');
      setDone(`We sent a link to ${email.trim()}. Your email changes after you open it.`);
      setEmail('');
    } catch (err) {
      setError(authMessage(err));
    }
    setBusy(false);
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <h3 className="font-semibold">Change email</h3>
      <Input
        label="New email"
        type="email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        autoComplete="email"
        required
      />
      <Input
        label="Current password"
        type="password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        autoComplete="current-password"
        required
      />
      <Notice kind="error">{error}</Notice>
      <Notice kind="ok">{done}</Notice>
      <Button type="submit" variant="ghost" disabled={busy || !email || !password} className="self-start">
        {busy ? 'Sending…' : 'Send verification link'}
      </Button>
    </form>
  );
}

function DeleteAccount() {
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState('');
  const [confirmText, setConfirmText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const ready = password.length > 0 && confirmText.trim() === 'DELETE';

  const submit = async (e) => {
    e.preventDefault();
    if (!ready || busy) return;
    setBusy(true);
    setError('');

    const user = auth.currentUser;
    const uid = user.uid;

    try {
      await reauthenticate(password);
    } catch (err) {
      setError(authMessage(err));
      setBusy(false);
      return;
    }

    // Our data first: it needs your login token, which stops working once the login is gone
    try {
      await apiFetch('/me/account', { method: 'DELETE' });
    } catch (err) {
      setError(`We couldn’t delete your data: ${err.message}`);
      setBusy(false);
      return;
    }

    try {
      await deleteUser(user);
    } catch {
      setError(
        'Your data was deleted, but we couldn’t remove your login. Reload the page; you’ll be asked to set up a profile again, and you can then delete your account from Settings.'
      );
      setBusy(false);
      return;
    }

    try {
      await deleteChatDb(uid);
    } catch {
      // best effort: clearing your browser data removes it too
    }
    window.location.assign('/');
  };

  if (!open) {
    return (
      <Button variant="ghost" className="self-start" onClick={() => setOpen(true)}>
        Delete my account…
      </Button>
    );
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <p className="text-sm text-muted">
        This permanently deletes your profile, posts, follows, pending messages, and the chat history
        stored on this device. Reports you filed, or that name you, are kept for safety. This cannot be
        undone.
      </p>
      <Input
        label="Your password"
        type="password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        autoComplete="current-password"
        required
      />
      <Input
        label="Type DELETE to confirm"
        value={confirmText}
        onChange={(e) => setConfirmText(e.target.value)}
        autoComplete="off"
        required
      />
      <Notice kind="error">{error}</Notice>
      <div className="flex gap-3">
        <Button variant="ghost" className="flex-1" disabled={busy} onClick={() => setOpen(false)}>
          Cancel
        </Button>
        <Button type="submit" className="flex-[2]" disabled={!ready || busy}>
          {busy ? 'Deleting…' : 'Delete everything'}
        </Button>
      </div>
    </form>
  );
}

export default function Settings() {
  const user = auth.currentUser;
  const [settings, setSettings] = useState(null);
  const [status, setStatus] = useState('loading'); // loading | ready | error
  const [saveError, setSaveError] = useState('');

  const load = useCallback(async () => {
    setStatus('loading');
    try {
      setSettings(await apiFetch('/me/settings'));
      setStatus('ready');
    } catch {
      setStatus('error');
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Updates the screen straight away, and rolls back if the server refuses
  const update = async (patch) => {
    const before = settings;
    setSettings({ ...settings, ...patch });
    setSaveError('');
    try {
      setSettings(await apiFetch('/me/settings', { method: 'PUT', body: JSON.stringify(patch) }));
    } catch (err) {
      setSettings(before);
      setSaveError(err.message);
    }
  };

  return (
    <main className="mx-auto flex w-full max-w-md flex-col gap-4 px-5 py-8 md:py-10">
      <header>
        <Link to="/profile" className="text-sm font-semibold text-primary underline">
          Back to profile
        </Link>
        <h1 className="mt-2 font-display text-3xl font-bold tracking-tight">Settings</h1>
      </header>

      {status === 'loading' && (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-40" />
          <Skeleton className="h-56" />
        </div>
      )}

      {status === 'error' && (
        <div className="flex flex-col items-start gap-3">
          <Notice kind="error">Could not load your settings. Check that the server is running.</Notice>
          <Button variant="ghost" onClick={load}>Try again</Button>
        </div>
      )}

      {status === 'ready' && settings && (
        <>
          <Card className="flex flex-col gap-5 p-5">
            <h2 className="font-display text-xl font-semibold">Privacy</h2>

            <div className="flex flex-col gap-2">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <h3 className="font-semibold">Location sharing</h3>
                  <p className="text-sm text-muted">
                    {settings.locationPaused ? 'Paused' : 'On'}
                  </p>
                </div>
                <Button
                  variant="ghost"
                  className="h-10! px-4 text-sm"
                  onClick={() => update({ locationPaused: !settings.locationPaused })}
                >
                  {settings.locationPaused ? 'Resume' : 'Pause'}
                </Button>
              </div>
              <p className="text-xs text-muted">
                While paused, your stored location is removed, so people can’t find you in Nearby, and you
                can’t search nearby either. To share again, resume here and open the Nearby tab.
              </p>
            </div>
            <label className="flex items-start gap-2.5">
              <input
                type="checkbox"
                checked={settings.showActivity}
                onChange={(e) => update({ showActivity: e.target.checked })}
                className="mt-1 size-4 accent-primary"
              />
              <span>
                <span className="block text-[15px] font-medium">Show when I’m active</span>
                <span className="block text-xs text-muted">
                  Others see “Active today” or “Active this week” on Nearby cards. Turn this off to hide it.
                </span>
              </span>
            </label>
            <fieldset className="flex flex-col gap-3">
              <legend className="mb-1 font-semibold">Who can message me</legend>
              {POLICIES.map((p) => (
                <label key={p.key} className="flex items-start gap-2.5">
                  <input
                    type="radio"
                    name="messagePolicy"
                    value={p.key}
                    checked={settings.messagePolicy === p.key}
                    onChange={() => update({ messagePolicy: p.key })}
                    className="mt-1 size-4 accent-primary"
                  />
                  <span>
                    <span className="block text-[15px] font-medium">{p.label}</span>
                    <span className="block text-xs text-muted">{p.hint}</span>
                  </span>
                </label>
              ))}
            </fieldset>

            <Notice kind="error">{saveError}</Notice>
          </Card>
          <HiddenPeople />
          <Card className="flex flex-col gap-6 p-5">
            <div>
              <h2 className="font-display text-xl font-semibold">Account</h2>
              <p className="mt-1 text-sm text-muted">
                Signed in as {user.email}
                {user.emailVerified ? ' (verified)' : ' (not verified yet)'}
              </p>
            </div>
            <PasswordForm />
            <EmailForm />
          </Card>

          <Card className="flex flex-col gap-4 p-5">
            <h2 className="font-display text-xl font-semibold">Delete account</h2>
            <DeleteAccount />
          </Card>
        </>
      )}
    </main>
  );
}