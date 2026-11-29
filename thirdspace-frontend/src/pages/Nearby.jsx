import { useState, useEffect, useCallback, useMemo } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { MapPin, CircleAlert } from 'lucide-react';
import { apiFetch } from '../api';
import { useToast } from '../lib/toastContext';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Avatar from '../components/ui/Avatar';
import TagPill from '../components/ui/TagPill';
import FollowButton from '../components/FollowButton';
import MatchRing from '../components/MatchRing';

const RADII = [
  { value: 1000, label: '1 km' },
  { value: 2000, label: '2 km' },
  { value: 5000, label: '5 km' },
];
const INITIAL_RADIUS = 1000;
const MAX_FILTER_TAGS = 8;

function getPosition() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error('Location is not supported by this browser.'));
      return;
    }
    navigator.geolocation.getCurrentPosition(resolve, reject, { timeout: 10000 });
  });
}

function MatchCard({ match, onFollowChange, onHide }) {
  const navigate = useNavigate();
  const sharedText =
    match.sharedTags.length > 0
      ? `You both like ${match.sharedTags.join(', ')}`
      : 'Different interests, same neighbourhood';
  const meta = [match.distanceLabel, match.activity].filter(Boolean).join(' · ');

  return (
    <Card className="flex items-start gap-3.5 p-4">
      <Link to={`/u/${match.userId}`} aria-label={`View profile of ${match.displayName}`}>
        <Avatar name={match.displayName} />
      </Link>

      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <div>
          <Link to={`/u/${match.userId}`} className="block truncate text-base font-bold hover:underline">
            {match.displayName}
          </Link>
          <span className="text-xs text-muted">{meta}</span>
        </div>
        <span className="text-[13px] text-muted">{sharedText}</span>
        <div className="flex flex-wrap gap-1.5">
          {match.interests.map((tag) => (
            <TagPill key={tag} shared={match.sharedTags.includes(tag)}>{tag}</TagPill>
          ))}
        </div>

        <div className="mt-1.5 flex flex-wrap items-center gap-2">
          <FollowButton
            userId={match.userId}
            following={match.isFollowing}
            onChange={(result) => onFollowChange(match.userId, result)}
          />
          <Button
            variant="ghost"
            className="h-10! px-4 text-sm"
            onClick={() =>
              navigate(`/chats/${match.userId}`, { state: { peerName: match.displayName } })
            }
          >
            Message
          </Button>
          <button
            type="button"
            onClick={() => onHide(match)}
            aria-label={`Not interested in ${match.displayName}`}
            className="ml-auto text-xs text-muted underline"
          >
            Not interested
          </button>
        </div>
      </div>

      <MatchRing percent={match.compatibility} />
    </Card>
  );
}

function Skeleton() {
  return (
    <div className="flex flex-col gap-3" aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <div key={i} className="h-40 animate-pulse rounded-[20px] bg-track" />
      ))}
    </div>
  );
}

export default function Nearby() {
  const toast = useToast();
  const [radius, setRadius] = useState(INITIAL_RADIUS);
  const [matches, setMatches] = useState([]);
  const [filter, setFilter] = useState(null);
  // checking | prompt | locating | loading | done | error
  const [status, setStatus] = useState('checking');
  const [error, setError] = useState('');
  const [paused, setPaused] = useState(false);

  const loadMatches = useCallback(async (r) => {
    const data = await apiFetch(`/me/recommendations?radius=${r}`);
    setMatches(data.recommendations);
  }, []);

  const shareLocation = useCallback(
    async (r) => {
      setStatus('locating');
      setError('');
      setPaused(false);
      try {
        const pos = await getPosition();
        await apiFetch('/me/location', {
          method: 'PUT',
          body: JSON.stringify({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
        });
        setStatus('loading');
        await loadMatches(r);
        setStatus('done');
      } catch (err) {
        setPaused(err.status === 403); // location sharing is paused in Settings
        setError(
          err.code === 1
            ? 'Location permission was denied. Allow it in your browser settings to see people nearby.'
            : err.message
        );
        setStatus('error');
      }
    },
    [loadMatches]
  );

  // If permission was already granted, skip the explainer and go straight in.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const perm = await navigator.permissions?.query({ name: 'geolocation' });
        if (cancelled) return;
        if (perm?.state === 'granted') shareLocation(INITIAL_RADIUS);
        else setStatus('prompt');
      } catch {
        if (!cancelled) setStatus('prompt');
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [shareLocation]);

  const changeRadius = async (r) => {
    setRadius(r);
    setStatus('loading');
    try {
      await loadMatches(r);
      setStatus('done');
    } catch (err) {
      setError(err.message);
      setStatus('error');
    }
  };

  // Update just the one card, without reloading the list or losing your place
  const handleFollowChange = (userId, result) =>
    setMatches((prev) =>
      prev.map((m) => (m.userId === userId ? { ...m, isFollowing: result.isFollowing } : m))
    );

  const handleHide = async (match) => {
    try {
      await apiFetch(`/me/hidden/${match.userId}`, { method: 'PUT' });
    } catch (err) {
      toast.error(err.message || 'Could not hide this person.');
      return;
    }

    setMatches((prev) => prev.filter((m) => m.userId !== match.userId));
    toast.show({
      message: `Hidden ${match.displayName}. You won’t see them in Nearby.`,
      action: { label: 'Undo', onClick: () => undoHide(match) },
    });
  };

  const undoHide = async (match) => {
    try {
      await apiFetch(`/me/hidden/${match.userId}`, { method: 'DELETE' });
      setMatches((prev) =>
        [...prev, match].sort((a, b) => b.compatibility - a.compatibility)
      );
    } catch {
      toast.error('Could not undo. You can unhide them in Settings.');
    }
  };

  // The most common interests among the people shown
  const topTags = useMemo(() => {
    const counts = new Map();
    for (const m of matches) {
      for (const tag of m.interests) counts.set(tag, (counts.get(tag) ?? 0) + 1);
    }
    return [...counts.entries()]
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      .slice(0, MAX_FILTER_TAGS)
      .map(([tag]) => tag);
  }, [matches]);

  const shown = filter ? matches.filter((m) => m.interests.includes(filter)) : matches;
  const radiusText = radius >= 1000 ? `${radius / 1000} km` : `${radius} m`;
  const hasLocation = ['loading', 'done'].includes(status);

  return (
    <main className="mx-auto flex w-full max-w-md flex-col gap-4 px-5 py-8 md:py-10">
      <header>
        <h1 className="font-display text-3xl font-bold tracking-tight">People near you</h1>
        <p className="mt-1 text-sm text-muted">Based on your approximate location</p>
      </header>

      {status === 'prompt' && (
        <Card className="flex flex-col items-start gap-4">
          <MapPin size={28} className="text-primary" aria-hidden="true" />
          <div>
            <h2 className="font-display text-xl font-semibold">Find people around you</h2>
            <p className="mt-1 text-sm text-muted">
              We use your approximate location (rounded to about 100 m) to find compatible people close by.
              Others only ever see a distance like “within 1 km”, never where you are.
            </p>
          </div>
          <Button onClick={() => shareLocation(radius)}>Share my location</Button>
        </Card>
      )}

      {hasLocation && (
        <div role="group" aria-label="Search radius" className="flex gap-1 rounded-xl bg-track p-1">
          {RADII.map((r) => (
            <button
              key={r.value}
              type="button"
              aria-pressed={radius === r.value}
              onClick={() => changeRadius(r.value)}
              className={`h-9 flex-1 rounded-lg text-sm font-semibold transition-colors ${
                radius === r.value ? 'bg-surface text-ink' : 'text-muted hover:text-ink'
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
      )}

      {status === 'done' && matches.length > 1 && topTags.length > 0 && (
        <div className="flex flex-col gap-2">
          <span className="text-[13px] font-semibold text-muted">Show only</span>
          <div className="flex flex-wrap gap-2">
            {topTags.map((tag) => (
              <button
                key={tag}
                type="button"
                aria-pressed={filter === tag}
                onClick={() => setFilter(filter === tag ? null : tag)}
                className={`rounded-full border px-3 py-1 text-sm font-medium transition-colors ${
                  filter === tag
                    ? 'border-primary bg-primary text-white'
                    : 'border-field bg-surface text-ink hover:bg-primary-soft'
                }`}
              >
                #{tag}
              </button>
            ))}
          </div>
        </div>
      )}

      {(status === 'checking' || status === 'locating' || status === 'loading') && <Skeleton />}

      {status === 'error' && (
        <div className="flex flex-col items-start gap-3">
          <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
            <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
            {error}
          </p>
          {paused ? (
            <Link to="/settings" className="text-sm font-semibold text-primary underline">
              Open Settings
            </Link>
          ) : (
            <Button variant="ghost" onClick={() => shareLocation(radius)}>Try again</Button>
          )}
        </div>
      )}

      {status === 'done' && matches.length === 0 && (
        <Card className="text-center text-muted">No one within {radiusText} yet. Try a wider radius.</Card>
      )}

      {status === 'done' && matches.length > 0 && shown.length === 0 && (
        <Card className="flex flex-col items-start gap-3">
          <p className="text-muted">No one nearby is into #{filter}.</p>
          <Button variant="ghost" className="h-10! px-4 text-sm" onClick={() => setFilter(null)}>
            Clear filter
          </Button>
        </Card>
      )}

      {status === 'done' && shown.length > 0 && (
        <>
          <div className="flex flex-col gap-3">
            {shown.map((m) => (
              <MatchCard key={m.userId} match={m} onFollowChange={handleFollowChange} onHide={handleHide} />
            ))}
          </div>
          <Button variant="ghost" className="self-center" onClick={() => shareLocation(radius)}>
            Update my location
          </Button>
        </>
      )}
    </main>
  );
}