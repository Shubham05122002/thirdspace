import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CircleAlert } from 'lucide-react';
import { apiFetch } from '../api';
import { useNotifications } from '../lib/notificationContext';
import { useToast } from '../lib/toastContext';
import { timeAgo } from '../lib/format';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Avatar from '../components/ui/Avatar';
import Skeleton from '../components/ui/Skeleton';

function describe(n) {
  const who = n.actorName;
  switch (n.type) {
    case 'follow':
      return { text: `${who} started following you`, to: `/u/${n.actorId}` };
    case 'group_invite':
      return { text: `${who} invited you to ${n.data.groupName}`, to: '/groups' };
    case 'group_join':
      return { text: `${who} joined ${n.data.groupName}`, to: `/groups/${n.data.groupId}` };
    case 'plan_join':
      return { text: `${who} joined your plan “${n.data.planText}”`, to: `/groups/plan-${n.data.planId}` };
    case 'plan_cancelled':
      return { text: `${who} cancelled the plan “${n.data.planText}”`, to: '/nearby?tab=plans' };
    default:
      return { text: `New activity from ${who}`, to: '/feed' };
  }
}

export default function Notifications() {
  const toast = useToast();
  const { clear } = useNotifications();
  const [items, setItems] = useState(null);
  const [status, setStatus] = useState('loading'); // loading | ready | error

  const load = useCallback(async () => {
    setStatus('loading');
    try {
      const data = await apiFetch('/me/notifications');
      setItems(data.notifications);
      setStatus('ready');
      if (data.unread > 0) {
        // Opening the page marks everything as seen. The list still shows what was new.
        apiFetch('/me/notifications/read', { method: 'PUT' })
          .then(clear)
          .catch(() => {});
      }
    } catch {
      setStatus('error');
    }
  }, [clear]);

  useEffect(() => {
    load();
  }, [load]);

  const clearAll = async () => {
    if (!window.confirm('Clear all notifications?')) return;
    try {
      await apiFetch('/me/notifications', { method: 'DELETE' });
      setItems([]);
      clear();
    } catch (err) {
      toast.error(err.message || 'Could not clear notifications.');
    }
  };

  return (
    <main className="mx-auto flex w-full max-w-md flex-col gap-4 px-5 py-8 md:py-10">
      <header className="flex items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-bold tracking-tight">Notifications</h1>
          <p className="mt-1 text-sm text-muted">Follows, invitations and plans</p>
        </div>
        {items?.length > 0 && (
          <Button variant="ghost" className="h-10! shrink-0 px-4 text-sm" onClick={clearAll}>
            Clear all
          </Button>
        )}
      </header>

      {status === 'loading' && (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-16" />
          <Skeleton className="h-16" />
          <Skeleton className="h-16" />
        </div>
      )}

      {status === 'error' && (
        <div className="flex flex-col items-start gap-3">
          <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
            <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
            Could not load your notifications. Check that the server is running.
          </p>
          <Button variant="ghost" onClick={load}>Try again</Button>
        </div>
      )}

      {status === 'ready' && items.length === 0 && (
        <Card className="text-muted">
          Nothing yet. When someone follows you, invites you to a group, or joins your plan, you’ll see it here.
        </Card>
      )}

      {status === 'ready' && items.length > 0 && (
        <ul className="flex flex-col gap-2">
          {items.map((n) => {
            const { text, to } = describe(n);
            return (
              <li key={n.id}>
                <Link
                  to={to}
                  className={`flex items-center gap-3 rounded-[20px] border p-3.5 hover:bg-primary-soft ${
                    n.read ? 'border-line bg-surface' : 'border-primary-soft bg-primary-soft'
                  }`}
                >
                  <Avatar name={n.actorName} size={40} />
                  <div className="min-w-0 flex-1">
                    <p className="break-words text-[15px]">{text}</p>
                    <span className="text-xs text-muted">{timeAgo(n.createdAt)}</span>
                  </div>
                  {!n.read && (
                    <span className="size-2.5 shrink-0 rounded-full bg-accent-strong">
                      <span className="sr-only">New</span>
                    </span>
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </main>
  );
}