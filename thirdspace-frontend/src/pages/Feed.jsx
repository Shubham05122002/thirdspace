import { useState, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { Bell, CircleAlert } from 'lucide-react';
import { auth } from '../firebase';
import { apiFetch } from '../api';
import { useMe } from '../lib/meContext';
import { useToast } from '../lib/toastContext';
import { useNotifications } from '../lib/notificationContext';
import { useLocationReady } from '../lib/useLocationReady';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Avatar from '../components/ui/Avatar';
import Skeleton from '../components/ui/Skeleton';
import PostCard from '../components/PostCard';
import PlansPreview from '../components/PlansPreview';
import LocationCard from '../components/LocationCard';
import ReportDialog from '../components/ReportDialog';

const MAX_LENGTH = 500;
const PAGE_SIZE = 20;
const TABS = [
  { key: 'nearby', label: 'Nearby' },
  { key: 'following', label: 'Following' },
  { key: 'everyone', label: 'Everyone' },
];
const RADII = [
  { value: 1000, label: '1 km' },
  { value: 2000, label: '2 km' },
  { value: 5000, label: '5 km' },
];

const queryFor = (scope, radius) =>
  scope === 'nearby' ? `scope=nearby&radius=${radius}` : `scope=${scope}`;

function readDraft(key) {
  try {
    return localStorage.getItem(key) ?? '';
  } catch {
    return ''; // storage can be blocked (for example in private browsing)
  }
}

export default function Feed() {
  const { username } = useMe();
  const toast = useToast();
  const { unread } = useNotifications();
  const draftKey = `thirdspace-draft-${auth.currentUser.uid}`;

  const [scope, setScope] = useState('nearby');
  const [radius, setRadius] = useState(1000);
  const [text, setText] = useState(() => readDraft(draftKey));
  const [posts, setPosts] = useState([]);
  const [nextCursor, setNextCursor] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [moreError, setMoreError] = useState('');
  const [needsLocation, setNeedsLocation] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const [posting, setPosting] = useState(false);
  const [postError, setPostError] = useState('');
  const [reporting, setReporting] = useState(null); // the post being reported, or null
  const activeKey = useRef('');

  // The Nearby tab needs your location, checked against the browser right now
  const loc = useLocationReady(scope === 'nearby');
  const waitingForLocation = scope === 'nearby' && loc.phase !== 'ready';

  // Keep a half-written post on this device until you publish or clear it
  useEffect(() => {
    try {
      if (text) localStorage.setItem(draftKey, text);
      else localStorage.removeItem(draftKey);
    } catch {
      // the draft just won't be saved
    }
  }, [text, draftKey]);

  useEffect(() => {
    let cancelled = false; // ignore a slow response from a tab you already left
    activeKey.current = `${scope}|${radius}|${reloadKey}`;
    setLoadError('');
    setMoreError('');
    setNeedsLocation(false);
    setNextCursor(null);

    if (waitingForLocation) {
      setPosts([]);
      setLoading(loc.phase === 'checking');
      return undefined;
    }

    setLoading(true);
    apiFetch(`/posts?${queryFor(scope, radius)}&limit=${PAGE_SIZE}`)
      .then((data) => {
        if (cancelled) return;
        setPosts(data.posts);
        setNextCursor(data.nextCursor);
      })
      .catch((err) => {
        if (cancelled) return;
        if (scope === 'nearby' && err.status === 400) {
          setPosts([]);
          setNeedsLocation(true); // your saved location is missing or too old
        } else {
          setLoadError('Could not load the feed. Check that the server is running.');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [scope, radius, reloadKey, waitingForLocation, loc.phase]);

  const loadMore = async () => {
    if (!nextCursor || loadingMore) return;
    const startedFor = activeKey.current;
    setLoadingMore(true);
    setMoreError('');
    try {
      const data = await apiFetch(
        `/posts?${queryFor(scope, radius)}&limit=${PAGE_SIZE}&cursor=${encodeURIComponent(nextCursor)}`
      );
      if (activeKey.current !== startedFor) return; // you switched tabs meanwhile
      setPosts((prev) => {
        const seen = new Set(prev.map((p) => p.id));
        return [...prev, ...data.posts.filter((p) => !seen.has(p.id))];
      });
      setNextCursor(data.nextCursor);
    } catch (err) {
      if (activeKey.current === startedFor) setMoreError(err.message);
    } finally {
      setLoadingMore(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const trimmed = text.trim();
    if (!trimmed || posting) return;

    setPosting(true);
    setPostError('');
    try {
      const created = await apiFetch('/posts', {
        method: 'POST',
        body: JSON.stringify({ text: trimmed }),
      });
      setPosts((prev) => [created, ...prev]); // your own post shows in every tab
      setText(''); // also clears the saved draft
    } catch (err) {
      setPostError(err.message);
    }
    setPosting(false);
  };

  const handleDelete = async (post) => {
    if (!window.confirm('Delete this post? This cannot be undone.')) return;
    try {
      await apiFetch(`/posts/${post.id}`, { method: 'DELETE' });
      setPosts((prev) => prev.filter((p) => p.id !== post.id));
      toast.success('Post deleted.');
    } catch (err) {
      toast.error(err.message || 'Could not delete this post.');
    }
  };

  // Following someone updates every post by them, in whichever tab you're on
  const handleFollowChange = (authorId, result) =>
    setPosts((prev) =>
      prev.map((p) => (p.authorId === authorId ? { ...p, isFollowing: result.isFollowing } : p))
    );

  const nearLimit = text.length > MAX_LENGTH - 50;
  const radiusText = radius >= 1000 ? `${radius / 1000} km` : `${radius} m`;
  const noPosts = !loading && !loadError && !needsLocation && !waitingForLocation && posts.length === 0;
  const showLocationCard = waitingForLocation && loc.phase !== 'checking';

  return (
    <main className="mx-auto flex w-full max-w-md flex-col gap-4 px-5 py-8 md:py-10">
      <header className="flex items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-bold tracking-tight">Feed</h1>
          <p className="mt-1 text-sm text-muted">Share what you’re up to. We’ll tag your interests for you.</p>
        </div>
        <Link
          to="/notifications"
          aria-label={unread > 0 ? `Notifications, ${unread} new` : 'Notifications'}
          className="relative flex size-11 shrink-0 items-center justify-center rounded-xl hover:bg-track"
        >
          <Bell size={22} aria-hidden="true" />
          {unread > 0 && (
            <span className="absolute right-1 top-1 flex min-w-4 items-center justify-center rounded-full bg-accent-strong px-1 text-[10px] font-bold leading-4 text-white">
              <span aria-hidden="true">{unread > 9 ? '9+' : unread}</span>
            </span>
          )}
        </Link>
      </header>

      <Card className="p-4">
        <form onSubmit={handleSubmit} className="flex flex-col gap-3">
          <div className="flex gap-3">
            <Avatar name={username ?? '?'} size={40} />
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={MAX_LENGTH}
              rows={3}
              aria-label="Write a story"
              placeholder="Went hiking this weekend and found an amazing trail…"
              className="min-h-20 flex-1 resize-none bg-transparent text-base text-ink placeholder:text-muted focus-visible:outline-none"
            />
          </div>
          <div className="flex items-center justify-between">
            <span className={`text-xs ${nearLimit ? 'font-semibold text-accent-strong' : 'text-muted'}`}>
              {text ? 'Draft saved on this device · ' : ''}
              {text.length}/{MAX_LENGTH}
            </span>
            <Button type="submit" className="h-10" disabled={posting || !text.trim()}>
              {posting ? 'Posting…' : 'Post'}
            </Button>
          </div>
        </form>
      </Card>

      {postError && (
        <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
          <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
          {postError}
        </p>
      )}

      <div role="tablist" aria-label="Feed" className="flex gap-1 rounded-xl bg-track p-1">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={scope === t.key}
            onClick={() => setScope(t.key)}
            className={`h-9 flex-1 rounded-lg text-sm font-semibold transition-colors ${
              scope === t.key ? 'bg-surface text-ink' : 'text-muted hover:text-ink'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {scope === 'nearby' && !needsLocation && !waitingForLocation && (
        <div role="group" aria-label="Search radius" className="flex gap-1 rounded-xl bg-track p-1">
          {RADII.map((r) => (
            <button
              key={r.value}
              type="button"
              aria-pressed={radius === r.value}
              onClick={() => setRadius(r.value)}
              className={`h-8 flex-1 rounded-lg text-xs font-semibold transition-colors ${
                radius === r.value ? 'bg-surface text-ink' : 'text-muted hover:text-ink'
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
      )}

      {scope === 'nearby' && !needsLocation && !waitingForLocation && !loading && (
        <PlansPreview radius={radius} />
      )}

      {showLocationCard && <LocationCard {...loc} />}

      {!loading && needsLocation && (
        <LocationCard
          phase="needs"
          busy={loc.busy}
          error={loc.error}
          request={async () => {
            await loc.request();
            setReloadKey((k) => k + 1);
          }}
        />
      )}

      {loadError && (
        <div className="flex flex-col items-start gap-3">
          <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
            <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
            {loadError}
          </p>
          <Button variant="ghost" onClick={() => setReloadKey((k) => k + 1)}>Try again</Button>
        </div>
      )}

      {loading && (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
        </div>
      )}

      {noPosts && scope === 'nearby' && (
        <Card className="flex flex-col items-start gap-3">
          <p className="text-muted">
            No stories within {radiusText} yet. Try a wider radius, or see what everyone is posting.
          </p>
          <Button variant="ghost" className="h-10! px-4 text-sm" onClick={() => setScope('everyone')}>
            See everyone
          </Button>
        </Card>
      )}

      {noPosts && scope === 'following' && (
        <Card className="flex flex-col items-start gap-3">
          <p className="text-muted">
            Your feed is empty. Follow people to see their stories here, or post one yourself.
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="ghost" className="h-10! px-4 text-sm" onClick={() => setScope('nearby')}>
              See people nearby
            </Button>
            <Link to="/nearby" className="text-sm font-semibold text-primary underline">
              Find people to follow
            </Link>
          </div>
        </Card>
      )}

      {noPosts && scope === 'everyone' && (
        <Card className="text-center text-muted">No stories yet. Be the first to share what you’re into.</Card>
      )}

      {!loading && posts.length > 0 && (
        <div className="flex flex-col gap-3">
          {posts.map((post) => (
            <PostCard
              key={post.id}
              post={post}
              onFollowChange={handleFollowChange}
              onDelete={handleDelete}
              onReport={setReporting}
            />
          ))}
        </div>
      )}

      {!loading && nextCursor && (
        <div className="flex flex-col items-center gap-2">
          {moreError && <p role="alert" className="text-sm text-error-ink">{moreError}</p>}
          <Button variant="ghost" disabled={loadingMore} onClick={loadMore}>
            {loadingMore ? 'Loading…' : 'Load more'}
          </Button>
        </div>
      )}

      <ReportDialog
        open={reporting !== null}
        onClose={() => setReporting(null)}
        targetType="post"
        targetId={reporting?.id}
        subject={reporting ? `${reporting.displayName}’s post` : 'this post'}
      />
    </main>
  );
}