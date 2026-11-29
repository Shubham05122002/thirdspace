import { useState } from 'react';
import { CircleAlert } from 'lucide-react';
import {
  createUserWithEmailAndPassword,
  sendEmailVerification,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
} from 'firebase/auth';
import { auth } from '../firebase';
import Logo from '../components/Logo';
import Card from '../components/ui/Card';
import Input from '../components/ui/Input';
import Button from '../components/ui/Button';

const FRIENDLY_ERRORS = {
  'auth/invalid-credential': 'Email or password is incorrect.',
  'auth/invalid-email': 'That email address does not look right.',
  'auth/missing-email': 'Enter your email address first.',
  'auth/email-already-in-use': 'An account with this email already exists. Try logging in.',
  'auth/weak-password': 'Password should be at least 6 characters.',
  'auth/too-many-requests': 'Too many attempts. Please wait a moment and try again.',
  'auth/network-request-failed': 'Network problem. Check your connection and try again.',
};

const COPY = {
  login: { button: 'Log in', busy: 'Please wait…' },
  signup: { button: 'Create account', busy: 'Please wait…' },
  reset: { button: 'Send reset link', busy: 'Sending…' },
};

export default function Login() {
  const [mode, setMode] = useState('login'); // login | signup | reset
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const switchMode = (next) => {
    setMode(next);
    setError('');
    setNotice('');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');
    setSubmitting(true);
    try {
      if (mode === 'reset') {
        await sendPasswordResetEmail(auth, email);
        setNotice(
          'If an account exists for that email, we’ve sent a reset link. Check your spam folder too.'
        );
        setSubmitting(false);
        return;
      }

      if (mode === 'signup') {
        const cred = await createUserWithEmailAndPassword(auth, email, password);
        sendEmailVerification(cred.user).catch(() => {}); // the app shows a reminder banner
      } else {
        await signInWithEmailAndPassword(auth, email, password);
      }
      // No navigation needed: App.jsx reacts to the auth change and redirects.
    } catch (err) {
      setError(FRIENDLY_ERRORS[err.code] || 'Something went wrong. Please try again.');
      setSubmitting(false);
    }
  };

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-md flex-col gap-8 px-7 py-14">
      <header className="flex flex-col gap-4">
        <Logo />
        <h1 className="font-display text-4xl font-bold tracking-tight">ThirdSpace</h1>
        <p className="text-lg text-muted">Find your people, a few streets away.</p>
      </header>

      <Card>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          {mode === 'reset' && (
            <p className="text-sm text-muted">
              Enter your email and we’ll send you a link to choose a new password.
            </p>
          )}

          <Input
            label="Email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            autoComplete="email"
            required
          />

          {mode !== 'reset' && (
            <Input
              label="Password"
              type={showPassword ? 'text' : 'password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 6 characters"
              autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
              required
              labelAction={
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  className="text-[13px] font-semibold text-primary"
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              }
            />
          )}

          {mode === 'login' && (
            <button
              type="button"
              onClick={() => switchMode('reset')}
              className="self-start text-sm font-semibold text-primary underline"
            >
              Forgot password?
            </button>
          )}

          {notice && (
            <p role="status" className="rounded-xl bg-primary-soft px-3 py-2 text-sm text-primary-ink">
              {notice}
            </p>
          )}

          {error && (
            <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
              <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
              {error}
            </p>
          )}

          <Button type="submit" disabled={submitting} className="w-full">
            {submitting ? COPY[mode].busy : COPY[mode].button}
          </Button>

          <p className="text-center text-sm text-muted">
            {mode === 'reset' ? (
              <button
                type="button"
                onClick={() => switchMode('login')}
                className="font-semibold text-primary underline"
              >
                Back to log in
              </button>
            ) : (
              <>
                {mode === 'signup' ? 'Already have an account?' : 'New here?'}{' '}
                <button
                  type="button"
                  onClick={() => switchMode(mode === 'signup' ? 'login' : 'signup')}
                  className="font-semibold text-primary underline"
                >
                  {mode === 'signup' ? 'Log in' : 'Create an account'}
                </button>
              </>
            )}
          </p>
        </form>
      </Card>

      <p className="mt-auto text-[13px] leading-relaxed text-muted">
        We use your approximate location only to find people nearby. Your answers stay private.
      </p>
    </main>
  );
}