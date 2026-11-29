import { useState } from 'react';
import { apiFetch } from '../api';
import Button from '../components/ui/Button';
import Card from '../components/ui/Card';

// Standard BFI-10 items, in order. Backend scoring depends on this order.
const QUESTIONS = [
  'is reserved',
  'is generally trusting',
  'tends to be lazy',
  'is relaxed, handles stress well',
  'has few artistic interests',
  'is outgoing, sociable',
  'tends to find fault with others',
  'does a thorough job',
  'gets nervous easily',
  'has an active imagination',
];

const INTEREST_GROUPS = {
  Outdoors: ['hiking', 'cycling', 'camping', 'running', 'gardening'],
  'Food & drink': ['cooking', 'baking', 'coffee', 'restaurants'],
  Creative: ['photography', 'painting', 'music', 'writing', 'pottery'],
  'Games & screens': ['gaming', 'board games', 'movies', 'anime'],
  Active: ['fitness', 'yoga', 'swimming', 'dancing'],
  Social: ['travel', 'reading', 'volunteering', 'language exchange'],
};

const MIN_INTERESTS = 3;
const TOTAL_STEPS = QUESTIONS.length + 1;
const SCALE = [1, 2, 3, 4, 5];

function Chip({ selected, onClick, children }) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onClick}
      className={`rounded-full border px-3.5 py-1.5 text-sm font-medium transition-colors ${
        selected
          ? 'border-primary bg-primary text-white'
          : 'border-field bg-surface text-ink hover:bg-primary-soft'
      }`}
    >
      {children}
    </button>
  );
}

export default function Onboarding({ onComplete }) {
  const [step, setStep] = useState(0);
  const [answers, setAnswers] = useState(Array(QUESTIONS.length).fill(null));
  const [interests, setInterests] = useState([]);
  const [custom, setCustom] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const onInterestStep = step === QUESTIONS.length;
  const progress = ((step + 1) / TOTAL_STEPS) * 100;
  const known = new Set(Object.values(INTEREST_GROUPS).flat());
  const customTags = interests.filter((t) => !known.has(t));

  const setAnswer = (value) =>
    setAnswers((prev) => prev.map((a, i) => (i === step ? value : a)));

  const toggleInterest = (tag) =>
    setInterests((prev) => (prev.includes(tag) ? prev.filter((t) => t !== tag) : [...prev, tag]));

  const addCustom = () => {
    const tag = custom.trim().toLowerCase().slice(0, 40);
    if (tag && !interests.includes(tag)) setInterests((prev) => [...prev, tag]);
    setCustom('');
  };

  const handleFinish = async () => {
    setSubmitting(true);
    setError('');
    try {
      await apiFetch('/me/profile', {
        method: 'POST',
        body: JSON.stringify({ answers, interests }),
      });
      onComplete();
    } catch (err) {
      setError(err instanceof TypeError ? 'Could not reach the server.' : err.message);
      setSubmitting(false);
    } 
  };

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-md flex-col gap-7 px-7 py-14">
      <div className="flex flex-col gap-2.5">
        <div className="flex justify-between text-[13px] font-semibold text-muted">
          <span>About you</span>
          <span>{step + 1} of {TOTAL_STEPS}</span>
        </div>
        <div
          role="progressbar"
          aria-valuemin={1}
          aria-valuemax={TOTAL_STEPS}
          aria-valuenow={step + 1}
          className="h-1.5 rounded-full bg-track"
        >
          <div className="h-1.5 rounded-full bg-primary transition-all" style={{ width: `${progress}%` }} />
        </div>
      </div>

      {!onInterestStep && (
        <>
          <h1 className="font-display text-3xl font-bold leading-tight tracking-tight">
            I see myself as someone who…
          </h1>
          <Card className="px-6 py-7 text-2xl font-semibold leading-snug">{QUESTIONS[step]}</Card>

          <div className="flex flex-col gap-2.5">
            <div className="flex gap-2">
              {SCALE.map((n) => (
                <button
                  key={n}
                  type="button"
                  aria-pressed={answers[step] === n}
                  aria-label={
                    n === 1 ? '1, disagree strongly' : n === 5 ? '5, agree strongly' : String(n)
                  }
                  onClick={() => setAnswer(n)}
                  className={`h-14 flex-1 rounded-2xl border text-lg font-semibold transition-colors ${
                    answers[step] === n
                      ? 'border-primary bg-primary text-white'
                      : 'border-field bg-surface text-ink hover:bg-primary-soft'
                  }`}
                >
                  {n}
                </button>
              ))}
            </div>
            <div className="flex justify-between text-[13px] text-muted">
              <span>Disagree strongly</span>
              <span>Agree strongly</span>
            </div>
          </div>

          <p className="text-[13px] leading-relaxed text-muted">
            There are no right answers. This helps us balance groups, and it is never shown to other people.
          </p>
        </>
      )}

      {onInterestStep && (
        <>
          <div>
            <h1 className="font-display text-3xl font-bold leading-tight tracking-tight">
              What are you into?
            </h1>
            <p className="mt-2 text-muted">
              Pick at least {MIN_INTERESTS}.{' '}
              <span className="font-semibold text-ink">
                {Math.min(interests.length, MIN_INTERESTS)} of {MIN_INTERESTS} picked
              </span>
            </p>
          </div>

          <div className="flex flex-col gap-5">
            {Object.entries(INTEREST_GROUPS).map(([group, tags]) => (
              <section key={group} className="flex flex-col gap-2">
                <h2 className="text-[13px] font-semibold uppercase tracking-wide text-muted">{group}</h2>
                <div className="flex flex-wrap gap-2">
                  {tags.map((tag) => (
                    <Chip key={tag} selected={interests.includes(tag)} onClick={() => toggleInterest(tag)}>
                      {tag}
                    </Chip>
                  ))}
                </div>
              </section>
            ))}

            {customTags.length > 0 && (
              <section className="flex flex-col gap-2">
                <h2 className="text-[13px] font-semibold uppercase tracking-wide text-muted">Yours</h2>
                <div className="flex flex-wrap gap-2">
                  {customTags.map((tag) => (
                    <Chip key={tag} selected onClick={() => toggleInterest(tag)}>
                      {tag}
                    </Chip>
                  ))}
                </div>
              </section>
            )}

            <div className="flex gap-2">
              <input
                value={custom}
                onChange={(e) => setCustom(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), addCustom())}
                placeholder="Add your own…"
                aria-label="Add your own interest"
                className="h-12 flex-1 rounded-xl border border-field bg-surface px-3.5 text-base text-ink placeholder:text-muted focus-visible:outline-2 focus-visible:outline-primary"
              />
              <Button variant="ghost" onClick={addCustom} className="h-12">Add</Button>
            </div>
          </div>

          {error && (
            <p role="alert" className="rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">{error}</p>
          )}
        </>
      )}

      <div className="mt-auto flex gap-3">
        <Button variant="ghost" className="flex-1" disabled={step === 0 || submitting} onClick={() => setStep(step - 1)}>
          Back
        </Button>
        {onInterestStep ? (
          <Button className="flex-[2]" disabled={interests.length < MIN_INTERESTS || submitting} onClick={handleFinish}>
            {submitting ? 'Saving…' : 'Finish'}
          </Button>
        ) : (
          <Button className="flex-[2]" disabled={answers[step] === null} onClick={() => setStep(step + 1)}>
            Next
          </Button>
        )}
      </div>
    </main>
  );
}