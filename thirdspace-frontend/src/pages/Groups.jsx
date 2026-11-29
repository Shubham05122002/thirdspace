import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { CircleAlert, Plus, Trash2 } from 'lucide-react';
import { apiFetch } from '../api';
import { useChat } from '../chat/chatContext';
import { useToast } from '../lib/toastContext';
import { timeAgo } from '../lib/format';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import Avatar from '../components/ui/Avatar';
import Skeleton from '../components/ui/Skeleton';

function Badge({ count }) {
  if (!count) return null;
  return (
    <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-accent-strong text-xs font-bold text-white">
      <span aria-hidden="true">{count > 9 ? '9+' : count}</span>
      <span className="sr-only">{count} unread</span>
    </span>
  );
}

export default function Groups() {
  const navigate = useNavigate();
  const toast = useToast();
  const { db, refreshInvites, deleteGroupConversation } = useChat();

  const [groups, setGroups] = useState(null);
  const [invites, setInvites] = useState([]);
  const [status, setStatus] = useState('loading'); // loading | ready | error
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState('');
  const [creating, setCreating] = useState(false);
  const [formError, setFormError] = useState('');
  const [busyInvite, setBusyInvite] = useState(null);

  const local = useLiveQuery(() => db.groupConvos.toArray(), [db]);

  const load = useCallback(async () => {
    setStatus('loading');
    try {
      const [g, i] = await Promise.all([apiFetch('/groups'), apiFetch('/me/group-invites')]);
      setGroups(g.groups);
      setInvites(i.invites);
      setStatus('ready');
    } catch {
      setStatus('error');
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const localById = useMemo(() => new Map((local ?? []).map((c) => [c.groupId, c])), [local]);

  const rows = useMemo(
    () =>
      (groups ?? [])
        .map((g) => {
          const l = localById.get(g.id);
          return { ...g, lastText: l?.lastText ?? '', lastAt: l?.lastAt ?? 0, unread: l?.unread ?? 0 };
        })
        .sort((a, b) => b.lastAt - a.lastAt),
    [groups, localById]
  );

  // Chats on this device for groups you are no longer in (or all of them if the server can't be reached)
  const past = useMemo(() => {
    const live = new Set((groups ?? []).map((g) => g.id));
    return (local ?? [])
      .filter((c) => status === 'error' || (groups !== null && !live.has(c.groupId)))
      .sort((a, b) => b.lastAt - a.lastAt);
  }, [local, groups, status]);

  const create = async (e) => {
    e.preventDefault();
    const trimmed = name.trim();
    if (trimmed.length < 2 || creating) return;
    setCreating(true);
    setFormError('');
    try {
      const group = await apiFetch('/groups', { method: 'POST', body: JSON.stringify({ name: trimmed }) });
      toast.success('Group created. Invite people from the Members panel.');
      navigate(`/groups/${group.id}`);
    } catch (err) {
      setFormError(err.message);
      setCreating(false);
    }
  };

  const accept = async (invite) => {
    setBusyInvite(invite.groupId);
    try {
      await apiFetch(`/group-invites/${invite.groupId}/accept`, { method: 'PUT' });
      refreshInvites();
      navigate(`/groups/${invite.groupId}`);
    } catch (err) {
      toast.error(err.message);
      setBusyInvite(null);
      load();
      refreshInvites();
    }
  };

  const decline = async (invite) => {
    setBusyInvite(invite.groupId);
    try {
      await apiFetch(`/group-invites/${invite.groupId}`, { method: 'DELETE' });
      setInvites((prev) => prev.filter((i) => i.groupId !== invite.groupId));
      refreshInvites();
    } catch (err) {
      toast.error(err.message);
    }
    setBusyInvite(null);
  };

  const removeLocal = async (convo) => {
    if (!window.confirm('Delete this chat from your device? This cannot be undone.')) return;
    await deleteGroupConversation(convo.groupId);
    toast.success('Chat deleted from this device.');
  };

  return (
    <main className="mx-auto flex w-full max-w-md flex-col gap-4 px-5 py-8 md:py-10">
      <header className="flex items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-bold tracking-tight">Groups</h1>
          <p className="mt-1 text-sm text-muted">Group chats and plan chats</p>
        </div>
        {!showForm && (
          <Button className="h-10! shrink-0 px-4 text-sm" onClick={() => setShowForm(true)}>
            <span className="flex items-center gap-1.5">
              <Plus size={16} aria-hidden="true" /> New group
            </span>
          </Button>
        )}
      </header>

      {showForm && (
        <Card className="p-5">
          <form onSubmit={create} className="flex flex-col gap-4">
            <h2 className="font-display text-xl font-semibold">New group</h2>
            <Input
              label="Group name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={40}
              placeholder="Saturday hikers"
              autoComplete="off"
            />
            <p className="text-xs text-muted">
              Groups are invite-only, up to 12 people. You can invite people you follow who follow you back,
              or people from a plan you’re both in. They have to accept.
            </p>
            {formError && (
              <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
                <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
                {formError}
              </p>
            )}
            <div className="flex gap-3">
              <Button variant="ghost" className="flex-1" disabled={creating} onClick={() => setShowForm(false)}>
                Cancel
              </Button>
              <Button type="submit" className="flex-[2]" disabled={name.trim().length < 2 || creating}>
                {creating ? 'Creating…' : 'Create group'}
              </Button>
            </div>
          </form>
        </Card>
      )}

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
            Could not load your groups. Check that the server is running.
          </p>
          <Button variant="ghost" onClick={load}>Try again</Button>
        </div>
      )}

      {invites.length > 0 && (
        <section aria-label="Invitations" className="flex flex-col gap-2">
          <h2 className="font-display text-lg font-semibold">Invitations</h2>
          {invites.map((inv) => (
            <Card key={inv.groupId} className="flex flex-col gap-3 p-4">
              <p className="text-[15px]">
                <strong>{inv.inviterName}</strong> invited you to <strong>{inv.groupName}</strong>
                <span className="text-muted"> · {inv.memberCount} member{inv.memberCount === 1 ? '' : 's'}</span>
              </p>
              <div className="flex gap-2">
                <Button className="h-10! px-4 text-sm" disabled={busyInvite === inv.groupId} onClick={() => accept(inv)}>
                  Accept
                </Button>
                <Button
                  variant="ghost"
                  className="h-10! px-4 text-sm"
                  disabled={busyInvite === inv.groupId}
                  onClick={() => decline(inv)}
                >
                  Decline
                </Button>
              </div>
            </Card>
          ))}
        </section>
      )}

      {status === 'ready' && rows.length === 0 && invites.length === 0 && (
        <Card className="flex flex-col items-start gap-3">
          <p className="text-muted">
            No group chats yet. Start a group, or join a plan to get its chat.
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <Button className="h-10! px-4 text-sm" onClick={() => setShowForm(true)}>New group</Button>
            <Link to="/nearby?tab=plans" className="text-sm font-semibold text-primary underline">
              Browse plans
            </Link>
          </div>
        </Card>
      )}

      {rows.length > 0 && (
        <ul className="flex flex-col gap-3">
          {rows.map((g) => (
            <li key={g.id}>
              <Link
                to={`/groups/${g.id}`}
                className="flex items-center gap-3 rounded-[20px] border border-line bg-surface p-4 hover:bg-primary-soft"
              >
                <Avatar name={g.name} size={44} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-2">
                    <strong className="truncate">{g.name}</strong>
                    {g.lastAt > 0 && <span className="shrink-0 text-xs text-muted">{timeAgo(g.lastAt)}</span>}
                  </div>
                  <p className="truncate text-xs text-muted">
                    {g.kind === 'plan' ? 'Plan chat' : 'Group'} · {g.memberCount} member
                    {g.memberCount === 1 ? '' : 's'}
                  </p>
                  {g.lastText && (
                    <p className={`truncate text-sm ${g.unread ? 'font-semibold text-ink' : 'text-muted'}`}>
                      {g.lastText}
                    </p>
                  )}
                </div>
                <Badge count={g.unread} />
              </Link>
            </li>
          ))}
        </ul>
      )}

      {past.length > 0 && (
        <section aria-label="Past chats" className="flex flex-col gap-2">
          <h2 className="font-display text-lg font-semibold">Past chats on this device</h2>
          <p className="text-xs text-muted">
            {status === 'error' ? 'Saved chats from this device.' : 'You’re no longer in these. They stay here until you delete them.'}
          </p>
          <ul className="flex flex-col gap-2">
            {past.map((c) => (
              <li key={c.groupId} className="flex items-center gap-2 rounded-[20px] border border-line bg-surface p-3">
                <Link to={`/groups/${c.groupId}`} className="flex min-w-0 flex-1 items-center gap-3">
                  <Avatar name={c.name} size={40} />
                  <div className="min-w-0">
                    <strong className="block truncate">{c.name}</strong>
                    <span className="block truncate text-xs text-muted">{c.lastText}</span>
                  </div>
                </Link>
                <button
                  type="button"
                  onClick={() => removeLocal(c)}
                  aria-label={`Delete ${c.name} from this device`}
                  className="flex size-10 shrink-0 items-center justify-center rounded-xl text-muted hover:bg-track"
                >
                  <Trash2 size={18} aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}