import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CircleAlert, Plus, Search } from 'lucide-react';
import { apiFetch } from '../api';
import { useToast } from '../lib/toastContext';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Skeleton from '../components/ui/Skeleton';
import PlanCard from '../components/PlanCard';
import PlanForm from '../components/PlanForm';
import ReportDialog from '../components/ReportDialog';
import { useLocationReady } from '../lib/useLocationReady';
import LocationCard from '../components/LocationCard';

const RADII = [
  { value: 1000, label: '1 km' },
  { value: 2000, label: '2 km' },
  { value: 5000, label: '5 km' },
];
const WHEN = [
  { key: 'any', label: 'Any time' },
  { key: 'today', label: 'Today' },
  { key: 'weekend', label: 'This weekend' },
  { key: 'flexible', label: 'Flexible' },
];

// Day boundaries use the visitor's own timezone, so "Today" means their today
function whenParams(when) {
  const now = new Date();
  const enc = (d) => encodeURIComponent(d.toISOString());

  if (when === 'flexible') return 'flexible=true';

  if (when === 'today') {
    const end = new Date(now);
    end.setHours(23, 59, 59, 999);
    return `startsFrom=${enc(now)}&startsTo=${enc(end)}`;
  }

  if (when === 'weekend') {
    const day = now.getDay(); // 0 = Sunday ... 6 = Saturday
    const start = new Date(now);
    if (day !== 0 && day !== 6) {
      start.setDate(now.getDate() + (6 - day));
      start.setHours(0, 0, 0, 0);
    }
    const end = new Date(now);
    end.setDate(now.getDate() + (day === 0 ? 0 : 7 - day));
    end.setHours(23, 59, 59, 999);
    return `startsFrom=${enc(start)}&startsTo=${enc(end)}`;
  }

  return '';
}

function PlansList() {
  const toast = useToast();
  const [radius, setRadius] = useState(1000);
  const [search, setSearch] = useState('');
  const [q, setQ] = useState('');
  const [when, setWhen] = useState('any');
  const [openOnly, setOpenOnly] = useState(false);
  const [matchOnly, setMatchOnly] = useState(false);
  const [plans, setPlans] = useState([]);
  const [status, setStatus] = useState('loading'); // loading | done | error | nolocation
  const [error, setError] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const [reporting, setReporting] = useState(null);

  // Wait for a pause in typing before searching
  useEffect(() => {
    const timer = setTimeout(() => setQ(search.trim()), 350);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    let cancelled = false; // ignore a slow answer to a search you have already changed
    setStatus('loading');
    setError('');

    const parts = [`radius=${radius}`];
    if (q.length >= 2) parts.push(`q=${encodeURIComponent(q)}`);
    const whenQuery = whenParams(when);
    if (whenQuery) parts.push(whenQuery);
    if (openOnly) parts.push('openOnly=true');
    if (matchOnly) parts.push('matchOnly=true');

    apiFetch(`/plans?${parts.join('&')}`)
      .then((data) => {
        if (cancelled) return;
        setPlans(data.plans);
        setStatus('done');
      })
      .catch((err) => {
        if (cancelled) return;
        if (err.status === 400) {
          setStatus('nolocation');
        } else {
          setError(err.message);
          setStatus('error');
        }
      });

    return () => {
      cancelled = true;
    };
  }, [radius, q, when, openOnly, matchOnly, reloadKey]);

  const filtersActive = q.length >= 2 || when !== 'any' || openOnly || matchOnly;
  const clearFilters = () => {
    setSearch('');
    setQ('');
    setWhen('any');
    setOpenOnly(false);
    setMatchOnly(false);
  };

  const updatePlan = (updated) =>
    setPlans((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
  const removePlan = (id) => setPlans((prev) => prev.filter((p) => p.id !== id));

  const handleCreated = () => {
    setShowForm(false);
    toast.success('Plan posted. People nearby can see it now.');
    setReloadKey((k) => k + 1);
  };

  const radiusText = radius >= 1000 ? `${radius / 1000} km` : `${radius} m`;
  const chip = (active) =>
    `rounded-full border px-3 py-1 text-sm font-medium transition-colors ${
      active ? 'border-primary bg-primary text-white' : 'border-field bg-surface text-ink hover:bg-primary-soft'
    }`;

  return (
    <main className="mx-auto flex w-full max-w-md flex-col gap-4 px-5 py-8 md:py-10">
      <header className="flex items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-bold tracking-tight">Plans nearby</h1>
          <p className="mt-1 text-sm text-muted">Join something happening around you</p>
        </div>
        {!showForm && (
          <Button className="h-10! shrink-0 px-4 text-sm" onClick={() => setShowForm(true)}>
            <span className="flex items-center gap-1.5">
              <Plus size={16} aria-hidden="true" /> Post a plan
            </span>
          </Button>
        )}
      </header>

      {showForm && <PlanForm onCreated={handleCreated} onCancel={() => setShowForm(false)} />}

      <div className="relative">
        <Search
          size={18}
          aria-hidden="true"
          className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted"
        />
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          maxLength={60}
          aria-label="Search plans"
          placeholder="Search plans, interests or people"
          className="h-12 w-full rounded-xl border border-field bg-surface pl-10 pr-3.5 text-base text-ink placeholder:text-muted focus-visible:outline-2 focus-visible:outline-primary"
        />
      </div>

      <div className="flex flex-wrap gap-2" role="group" aria-label="When">
        {WHEN.map((w) => (
          <button key={w.key} type="button" aria-pressed={when === w.key} onClick={() => setWhen(w.key)} className={chip(when === w.key)}>
            {w.label}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap gap-2" role="group" aria-label="More filters">
        <button type="button" aria-pressed={openOnly} onClick={() => setOpenOnly((v) => !v)} className={chip(openOnly)}>
          Spots open
        </button>
        <button type="button" aria-pressed={matchOnly} onClick={() => setMatchOnly((v) => !v)} className={chip(matchOnly)}>
          Matches my interests
        </button>
      </div>

      <div role="group" aria-label="Search radius" className="flex gap-1 rounded-xl bg-track p-1">
        {RADII.map((r) => (
          <button
            key={r.value}
            type="button"
            aria-pressed={radius === r.value}
            onClick={() => setRadius(r.value)}
            className={`h-9 flex-1 rounded-lg text-sm font-semibold transition-colors ${
              radius === r.value ? 'bg-surface text-ink' : 'text-muted hover:text-ink'
            }`}
          >
            {r.label}
          </button>
        ))}
      </div>

      {status === 'loading' && (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-44" />
          <Skeleton className="h-44" />
        </div>
      )}

      {status === 'nolocation' && (
        <Card className="flex flex-col items-start gap-3">
          <p className="text-muted">
            Share your approximate location first, so we can show plans near you. You can do that on the People tab.
          </p>
          <Link
            to="/nearby"
            className="inline-flex h-12 items-center rounded-2xl bg-primary px-5 text-base font-semibold text-white hover:bg-primary-hover"
          >
            Go to People
          </Link>
        </Card>
      )}

      {status === 'error' && (
        <div className="flex flex-col items-start gap-3">
          <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
            <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
            {error || 'Could not load plans. Check that the server is running.'}
          </p>
          <Button variant="ghost" onClick={() => setReloadKey((k) => k + 1)}>Try again</Button>
        </div>
      )}

      {status === 'done' && plans.length === 0 && (
        <Card className="flex flex-col items-start gap-3">
          {filtersActive ? (
            <>
              <p className="text-muted">No plans match your search within {radiusText}.</p>
              <Button variant="ghost" className="h-10! px-4 text-sm" onClick={clearFilters}>
                Clear search and filters
              </Button>
            </>
          ) : (
            <>
              <p className="text-muted">
                No plans within {radiusText} yet. Be the first, or try a wider radius.
              </p>
              <Button className="h-10! px-4 text-sm" onClick={() => setShowForm(true)}>Post a plan</Button>
            </>
          )}
        </Card>
      )}

      {status === 'done' && plans.length > 0 && (
        <ul className="flex flex-col gap-3">
          {plans.map((plan) => (
            <li key={plan.id}>
              <PlanCard plan={plan} onChange={updatePlan} onRemove={removePlan} onReport={setReporting} />
            </li>
          ))}
        </ul>
      )}

      <ReportDialog
        open={reporting !== null}
        onClose={() => setReporting(null)}
        targetType="plan"
        targetId={reporting?.id}
        subject={reporting ? `${reporting.authorName}’s plan` : 'this plan'}
      />
    </main>
  );
}

export default function Plans() {
  const loc = useLocationReady();

  if (loc.phase === 'checking') {
    return (
      <main className="mx-auto flex w-full max-w-md flex-col gap-3 px-5 py-8 md:py-10">
        <Skeleton className="h-44" />
        <Skeleton className="h-44" />
      </main>
    );
  }

  if (loc.phase !== 'ready') {
    return (
      <main className="mx-auto flex w-full max-w-md flex-col gap-4 px-5 py-8 md:py-10">
        <LocationCard {...loc} />
      </main>
    );
  }

  return <PlansList />;
}