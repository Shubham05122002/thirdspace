import { useState } from 'react';
import { CircleAlert } from 'lucide-react';
import { apiFetch } from '../api';
import Card from './ui/Card';
import Button from './ui/Button';

const MIN_AHEAD_MS = 10 * 60 * 1000;

// <input type="datetime-local"> wants local time as "YYYY-MM-DDTHH:mm"
function toLocalInput(date) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

const DURATIONS = [
  { value: '1d', label: '1 day' },
  { value: '3d', label: '3 days' },
  { value: '7d', label: '7 days' },
];

const FIELD =
  'h-12 rounded-xl border border-field bg-surface px-3.5 text-base text-ink focus-visible:outline-2 focus-visible:outline-primary';

export default function PlanForm({ onCreated, onCancel }) {
  const [text, setText] = useState('');
  const [mode, setMode] = useState('flexible'); // flexible | timed
  const [when, setWhen] = useState('');
  const [duration, setDuration] = useState('3d');
  const [spots, setSpots] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const trimmed = text.trim();
  const timeOk =
    mode === 'flexible' ||
    (when !== '' && new Date(when).getTime() >= Date.now() + MIN_AHEAD_MS);
  const spotsNumber = spots === '' ? null : Number(spots);
  const spotsOk = spotsNumber === null || (Number.isInteger(spotsNumber) && spotsNumber >= 1 && spotsNumber <= 19);
  const valid = trimmed.length >= 3 && timeOk && spotsOk;

  const submit = async (e) => {
    e.preventDefault();
    if (!valid || busy) return;
    setBusy(true);
    setError('');
    try {
      const plan = await apiFetch('/plans', {
        method: 'POST',
        body: JSON.stringify({
          text: trimmed,
          startsAt: mode === 'timed' ? new Date(when).toISOString() : null,
          duration,
          spots: spotsNumber,
        }),
      });
      onCreated(plan);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <Card className="p-5">
      <form onSubmit={submit} className="flex flex-col gap-4">
        <h2 className="font-display text-xl font-semibold">Post a plan</h2>

        <div className="flex flex-col gap-1.5">
          <label htmlFor="plan-text" className="text-[13px] font-semibold">What do you want to do?</label>
          <textarea
            id="plan-text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={200}
            rows={3}
            placeholder="Anyone up for a sunrise hike this Saturday?"
            className="resize-none rounded-xl border border-field bg-surface px-3.5 py-2.5 text-base text-ink placeholder:text-muted focus-visible:outline-2 focus-visible:outline-primary"
          />
          <span className="text-xs text-muted">{text.length}/200. Don’t include an exact address. Work out the place in chat.</span>
        </div>

        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-[13px] font-semibold">When?</legend>
          <div className="flex gap-1 rounded-xl bg-track p-1">
            {[
              { key: 'flexible', label: 'Flexible' },
              { key: 'timed', label: 'Pick a time' },
            ].map((m) => (
              <button
                key={m.key}
                type="button"
                aria-pressed={mode === m.key}
                onClick={() => setMode(m.key)}
                className={`h-9 flex-1 rounded-lg text-sm font-semibold transition-colors ${
                  mode === m.key ? 'bg-surface text-ink' : 'text-muted hover:text-ink'
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>

          {mode === 'timed' ? (
            <>
              <input
                type="datetime-local"
                aria-label="Start time"
                value={when}
                min={toLocalInput(new Date(Date.now() + MIN_AHEAD_MS))}
                onChange={(e) => setWhen(e.target.value)}
                className={FIELD}
              />
              <span className="text-xs text-muted">
                At least 10 minutes from now. The plan disappears 3 hours after it starts.
              </span>
            </>
          ) : (
            <label className="flex items-center gap-3 text-sm">
              <span className="font-medium">Stays up for</span>
              <select value={duration} onChange={(e) => setDuration(e.target.value)} className={FIELD}>
                {DURATIONS.map((d) => (
                  <option key={d.value} value={d.value}>{d.label}</option>
                ))}
              </select>
            </label>
          )}
        </fieldset>

        <div className="flex flex-col gap-1.5">
          <label htmlFor="plan-spots" className="text-[13px] font-semibold">Spots (optional)</label>
          <input
            id="plan-spots"
            type="number"
            inputMode="numeric"
            min={1}
            max={19}
            value={spots}
            onChange={(e) => setSpots(e.target.value)}
            placeholder="No limit"
            className={`${FIELD} w-32`}
          />
          {!spotsOk && <span className="text-xs text-accent-strong">Enter a number from 1 to 19.</span>}
        </div>

        {error && (
          <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
            <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
            {error}
          </p>
        )}

        <div className="flex gap-3">
          <Button variant="ghost" className="flex-1" disabled={busy} onClick={onCancel}>Cancel</Button>
          <Button type="submit" className="flex-[2]" disabled={!valid || busy}>
            {busy ? 'Posting…' : 'Post plan'}
          </Button>
        </div>
      </form>
    </Card>
  );
}