import { useEffect, useRef, useState } from 'react';
import { apiFetch } from '../api';
import Button from './ui/Button';

const REASONS = [
  { key: 'spam', label: 'Spam or scam' },
  { key: 'harassment', label: 'Harassment or bullying' },
  { key: 'hate', label: 'Hate speech' },
  { key: 'sexual', label: 'Sexual or inappropriate content' },
  { key: 'violence', label: 'Violence or threats' },
  { key: 'impersonation', label: 'Pretending to be someone else' },
  { key: 'underage', label: 'Seems to be under 18' },
  { key: 'other', label: 'Something else' },
];

export default function ReportDialog({ open, onClose, targetType, targetId, subject, hint }) {
  const ref = useRef(null);
  const [reason, setReason] = useState('');
  const [details, setDetails] = useState('');
  const [status, setStatus] = useState('form'); // form | sending | done
  const [error, setError] = useState('');

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      setReason('');
      setDetails('');
      setStatus('form');
      setError('');
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  const submit = async (e) => {
    e.preventDefault();
    if (!reason || status === 'sending') return;
    setStatus('sending');
    setError('');
    try {
      await apiFetch('/reports', {
        method: 'POST',
        body: JSON.stringify({ targetType, targetId, reason, details: details.trim() }),
      });
      setStatus('done');
    } catch (err) {
      setError(err.message);
      setStatus('form');
    }
  };

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-labelledby="report-title"
      className="m-auto max-h-[90dvh] w-[calc(100%-2.5rem)] max-w-md overflow-y-auto rounded-[20px] border border-line bg-surface p-6 text-ink backdrop:bg-ink/40"
    >
      {status === 'done' ? (
        <div className="flex flex-col items-start gap-4">
          <h2 id="report-title" className="font-display text-xl font-semibold">Thanks for telling us</h2>
          <p className="text-sm text-muted">
            We’ll review this report. You can also block {subject} so they can’t contact you.
          </p>
          <Button onClick={onClose}>Close</Button>
        </div>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-4">
          <h2 id="report-title" className="font-display text-xl font-semibold">Report {subject}</h2>
          {hint && <p className="text-sm text-muted">{hint}</p>}

          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-[13px] font-semibold">What’s wrong?</legend>
            {REASONS.map((r) => (
              <label key={r.key} className="flex items-center gap-2.5 text-[15px]">
                <input
                  type="radio"
                  name="reason"
                  value={r.key}
                  checked={reason === r.key}
                  onChange={() => setReason(r.key)}
                  className="size-4 accent-primary"
                />
                {r.label}
              </label>
            ))}
          </fieldset>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="report-details" className="text-[13px] font-semibold">
              Anything else we should know? (optional)
            </label>
            <textarea
              id="report-details"
              value={details}
              onChange={(e) => setDetails(e.target.value)}
              maxLength={500}
              rows={3}
              className="resize-none rounded-xl border border-field bg-surface px-3.5 py-2.5 text-base text-ink focus-visible:outline-2 focus-visible:outline-primary"
            />
          </div>

          {error && (
            <p role="alert" className="rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">{error}</p>
          )}

          <div className="flex gap-3">
            <Button variant="ghost" className="flex-1" onClick={onClose}>Cancel</Button>
            <Button type="submit" className="flex-[2]" disabled={!reason || status === 'sending'}>
              {status === 'sending' ? 'Sending…' : 'Send report'}
            </Button>
          </div>
        </form>
      )}
    </dialog>
  );
}