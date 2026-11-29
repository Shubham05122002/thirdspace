import { useState, useEffect, useCallback } from 'react';
import { Link, Navigate, useParams } from 'react-router-dom';
import { CircleAlert } from 'lucide-react';
import { apiFetch } from '../api';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Avatar from '../components/ui/Avatar';
import Skeleton from '../components/ui/Skeleton';
import FollowButton from '../components/FollowButton';

const TABS = [
  { key: 'followers', label: 'Followers' },
  { key: 'following', label: 'Following' },
];

export default function FollowList() {
  const { userId, tab } = useParams();
  const [people, setPeople] = useState([]);
  const [status, setStatus] = useState('loading'); // loading | ready | error

  const valid = TABS.some((t) => t.key === tab);

  const load = useCallback(async () => {
    setStatus('loading');
    try {
      const data = await apiFetch(`/users/${userId}/${tab}`);
      setPeople(data.users);
      setStatus('ready');
    } catch {
      setStatus('error');
    }
  }, [userId, tab]);

  useEffect(() => {
    if (valid) load();
  }, [valid, load]);

  if (!valid) return <Navigate to={`/u/${userId}`} replace />;

  const updateFollowing = (id, isFollowing) =>
    setPeople((prev) => prev.map((p) => (p.userId === id ? { ...p, isFollowing } : p)));

  return (
    <main className="mx-auto flex w-full max-w-md flex-col gap-4 px-5 py-8 md:py-10">
      <Link to={`/u/${userId}`} className="text-sm font-semibold text-primary underline">
        Back to profile
      </Link>

      <div role="tablist" className="flex gap-1 rounded-xl bg-track p-1">
        {TABS.map((t) => (
          <Link
            key={t.key}
            role="tab"
            aria-selected={tab === t.key}
            to={`/u/${userId}/${t.key}`}
            className={`h-9 flex-1 rounded-lg text-center text-sm font-semibold leading-9 transition-colors ${
              tab === t.key ? 'bg-surface text-ink' : 'text-muted hover:text-ink'
            }`}
          >
            {t.label}
          </Link>
        ))}
      </div>

      {status === 'loading' && (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-20" />
          <Skeleton className="h-20" />
        </div>
      )}

      {status === 'error' && (
        <div className="flex flex-col items-start gap-3">
          <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
            <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
            Could not load this list.
          </p>
          <Button variant="ghost" onClick={load}>Try again</Button>
        </div>
      )}

      {status === 'ready' && people.length === 0 && (
        <Card className="text-center text-muted">
          {tab === 'followers' ? 'No followers yet.' : 'Not following anyone yet.'}
        </Card>
      )}

      {status === 'ready' && (
        <ul className="flex flex-col gap-3">
          {people.map((p) => (
            <li key={p.userId}>
              <Card className="flex items-center gap-3 p-4">
                <Link to={`/u/${p.userId}`} className="flex min-w-0 flex-1 items-center gap-3">
                  <Avatar name={p.displayName} size={44} />
                  <div className="min-w-0">
                    <strong className="block truncate">{p.displayName}</strong>
                    <span className="block truncate text-xs text-muted">
                      {p.interests.map((t) => `#${t}`).join(' ')}
                    </span>
                  </div>
                </Link>
                {!p.isSelf && (
                  <FollowButton
                    userId={p.userId}
                    following={p.isFollowing}
                    onChange={(result) => updateFollowing(p.userId, result.isFollowing)}
                  />
                )}
              </Card>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}