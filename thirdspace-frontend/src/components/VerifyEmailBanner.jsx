import { useState } from 'react';
import { sendEmailVerification } from 'firebase/auth';

export default function VerifyEmailBanner({ user }) {
  const [verified, setVerified] = useState(user.emailVerified);
  const [dismissed, setDismissed] = useState(false);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  if (verified || dismissed) return null;

  const resend = async () => {
    setBusy(true);
    try {
      await sendEmailVerification(user);
      setMessage('Verification email sent. Check your inbox and spam folder.');
    } catch (err) {
      setMessage(
        err.code === 'auth/too-many-requests'
          ? 'Please wait a few minutes before asking again.'
          : 'Could not send the email right now.'
      );
    }
    setBusy(false);
  };

  const check = async () => {
    setBusy(true);
    try {
      await user.reload();
      if (user.emailVerified) setVerified(true);
      else setMessage('Not verified yet. Open the link in the email first.');
    } catch {
      setMessage('Could not check right now. Try again.');
    }
    setBusy(false);
  };

  const link = 'font-semibold underline disabled:opacity-50';

  return (
    <div role="status" className="flex flex-wrap items-center gap-x-4 gap-y-1 bg-accent-soft px-4 py-2 text-sm text-accent-ink">
      <span>{message || 'Please verify your email address.'}</span>
      <button type="button" onClick={resend} disabled={busy} className={link}>Resend email</button>
      <button type="button" onClick={check} disabled={busy} className={link}>I’ve verified</button>
      <button type="button" onClick={() => setDismissed(true)} className={`${link} ml-auto`}>Dismiss</button>
    </div>
  );
}