import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { ArrowLeft, Send, Trash2, Users } from 'lucide-react';
import { apiFetch } from '../api';
import { useChat } from '../chat/chatContext';
import { useToast } from '../lib/toastContext';
import { clockTime } from '../lib/format';
import Avatar from '../components/ui/Avatar';
import Button from '../components/ui/Button';
import ReportDialog from '../components/ReportDialog';

const HEADER_BUTTON =
  'flex size-10 items-center justify-center rounded-xl text-muted hover:bg-track';
const PLAN_PREFIX = 'plan-';

export default function GroupThread() {
  const { groupId } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { db, sendGroupMessage, retryGroupMessage, markGroupRead, deleteGroupConversation } = useChat();

  // null = nothing stored yet, undefined = still loading
  const convo = useLiveQuery(() => db.groupConvos.get(groupId).then((c) => c ?? null), [db, groupId]);
  const stored = useLiveQuery(
    () => db.groupMessages.where('groupId').equals(groupId).sortBy('sentAt'),
    [db, groupId]
  );
  const messages = stored ?? [];

  const [info, setInfo] = useState(null);
  const [status, setStatus] = useState('loading'); // loading | ready | gone | error
  const [text, setText] = useState('');
  const [showMembers, setShowMembers] = useState(false);
  const [people, setPeople] = useState(null);
  const [inviteStatus, setInviteStatus] = useState('idle'); // idle | loading | ready | error
  const [reporting, setReporting] = useState(false);
  const [busy, setBusy] = useState(false);
  const bottomRef = useRef(null);

  const isPlan = groupId.startsWith(PLAN_PREFIX);
  const planId = isPlan ? groupId.slice(PLAN_PREFIX.length) : null;
  const kind = isPlan ? 'plan' : 'group';
  const name = info?.name ?? convo?.name ?? (isPlan ? 'Plan chat' : 'Group');
  const role = info?.role;
  const gone = status === 'gone';
  const full = info ? info.memberCount + info.pendingInvites >= info.maxMembers : false;

  const loadInfo = useCallback(async () => {
    try {
      setInfo(await apiFetch(`/groups/${groupId}`));
      setStatus('ready');
    } catch (err) {
      setStatus(err.status === 404 ? 'gone' : 'error');
    }
  }, [groupId]);

  useEffect(() => {
    setStatus('loading');
    setInfo(null);
    setPeople(null);
    setInviteStatus('idle');
    loadInfo();
  }, [loadInfo]);

  useEffect(() => {
    if (convo?.unread > 0) markGroupRead(groupId);
  }, [convo?.unread, groupId, markGroupRead]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'end' });
  }, [messages.length]);

  const submit = async (e) => {
    e?.preventDefault();
    const trimmed = text.trim();
    if (!trimmed || gone) return;
    setText('');
    await sendGroupMessage(groupId, name, kind, trimmed);
  };

  const onKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  };

  const openInvite = async () => {
    setInviteStatus('loading');
    try {
      const data = await apiFetch(`/groups/${groupId}/invitable`);
      setPeople(data.people);
      setInviteStatus('ready');
    } catch (err) {
      toast.error(err.message);
      setInviteStatus('error');
    }
  };

  const invite = async (person) => {
    try {
      await apiFetch(`/groups/${groupId}/invites`, {
        method: 'POST',
        body: JSON.stringify({ userId: person.userId }),
      });
      setPeople((prev) => prev.filter((p) => p.userId !== person.userId));
      toast.success(`Invited ${person.displayName}. They’ll see it in their Groups tab.`);
      loadInfo();
    } catch (err) {
      toast.error(err.message);
      if (err.status === 409) loadInfo();
    }
  };

  const removeMember = async (member) => {
    if (!window.confirm(`Remove ${member.displayName} from this group?`)) return;
    try {
      await apiFetch(`/groups/${groupId}/members/${member.userId}`, { method: 'DELETE' });
      toast.success(`${member.displayName} was removed.`);
      loadInfo();
    } catch (err) {
      toast.error(err.message);
    }
  };

  const leave = async () => {
    const question = isPlan
      ? 'Leave this plan? You’ll also leave its chat.'
      : 'Leave this group? You’ll stop receiving its messages.';
    if (!window.confirm(question)) return;
    setBusy(true);
    try {
      if (isPlan) await apiFetch(`/plans/${planId}/join`, { method: 'DELETE' });
      else await apiFetch(`/groups/${groupId}/leave`, { method: 'POST' });
      toast.success(isPlan ? 'You left the plan.' : 'You left the group.');
      navigate('/groups');
    } catch (err) {
      toast.error(err.message);
      setBusy(false);
    }
  };

  const deleteLocal = async () => {
    if (!window.confirm('Delete this chat from your device? This cannot be undone.')) return;
    await deleteGroupConversation(groupId);
    navigate('/groups');
  };

  const canRemove = (m) => !isPlan && role === 'admin' && !m.isMe && m.role === 'member';
  const canReport = role === 'member';

  return (
    <main className="mx-auto flex h-dvh w-full max-w-md flex-col bg-canvas">
      <header className="flex items-center gap-2 border-b border-line bg-surface px-3 py-2.5">
        <Link to="/groups" aria-label="Back to groups" className={HEADER_BUTTON}>
          <ArrowLeft size={20} aria-hidden="true" />
        </Link>
        <div className="flex min-w-0 flex-1 items-center gap-3">
          <Avatar name={name} size={36} />
          <div className="min-w-0">
            <strong className="block truncate">{name}</strong>
            <span className="block truncate text-xs text-muted">
              {isPlan ? 'Plan chat' : 'Group'}
              {info ? ` · ${info.memberCount} member${info.memberCount === 1 ? '' : 's'}` : ''}
            </span>
          </div>
        </div>
        {!gone && (
          <button
            type="button"
            aria-expanded={showMembers}
            onClick={() => setShowMembers((s) => !s)}
            aria-label="Members and settings"
            className={HEADER_BUTTON}
          >
            <Users size={18} aria-hidden="true" />
          </button>
        )}
        <button
          type="button"
          onClick={deleteLocal}
          aria-label="Delete this chat from your device"
          className={HEADER_BUTTON}
        >
          <Trash2 size={18} aria-hidden="true" />
        </button>
      </header>

      {gone && (
        <div className="border-b border-line bg-accent-soft px-4 py-3 text-sm text-accent-ink">
          <p className="font-semibold">You’re no longer in this chat</p>
          <p className="mt-0.5">
            The group has ended or you left it. Messages stay on this device until you delete them.
          </p>
        </div>
      )}

      {status === 'error' && (
        <div className="border-b border-line bg-error-bg px-4 py-2 text-sm text-error-ink">
          Couldn’t reach the server to load members.{' '}
          <button type="button" onClick={loadInfo} className="font-semibold underline">Retry</button>
        </div>
      )}

      {showMembers && info && (
        <section aria-label="Members" className="max-h-[60dvh] overflow-y-auto border-b border-line bg-surface px-4 py-4">
          <h2 className="font-display text-lg font-semibold">
            Members ({info.memberCount}
            {!isPlan ? ` of ${info.maxMembers}` : ''})
          </h2>
          <ul className="mt-3 flex flex-col gap-2">
            {info.members.map((m) => (
              <li key={m.userId} className="flex items-center gap-3">
                <Avatar name={m.displayName} size={32} />
                <Link to={`/u/${m.userId}`} className="min-w-0 flex-1 truncate font-medium hover:underline">
                  {m.displayName}
                  {m.isMe ? ' (you)' : ''}
                </Link>
                {m.role !== 'member' && (
                  <span className="text-xs text-muted">{m.role === 'host' ? 'Host' : 'Admin'}</span>
                )}
                {canRemove(m) && (
                  <Button variant="ghost" className="h-8! px-3 text-xs" onClick={() => removeMember(m)}>
                    Remove
                  </Button>
                )}
              </li>
            ))}
          </ul>

          {!isPlan && (
            <div className="mt-5 flex flex-col gap-2">
              <h3 className="font-semibold">Invite people</h3>
              <p className="text-xs text-muted">
                You can invite people you follow who follow you back, or people from a plan you’re both in.
                They have to accept.
                {info.pendingInvites > 0
                  ? ` ${info.pendingInvites} invitation${info.pendingInvites === 1 ? ' is' : 's are'} waiting.`
                  : ''}
              </p>

              {full && <p className="text-sm text-muted">This group is full.</p>}

              {!full && inviteStatus === 'idle' && (
                <Button variant="ghost" className="h-10! self-start px-4 text-sm" onClick={openInvite}>
                  Choose people
                </Button>
              )}
              {!full && inviteStatus === 'loading' && <p className="text-sm text-muted">Looking…</p>}
              {!full && inviteStatus === 'error' && (
                <Button variant="ghost" className="h-10! self-start px-4 text-sm" onClick={openInvite}>
                  Try again
                </Button>
              )}
              {!full && inviteStatus === 'ready' && people.length === 0 && (
                <p className="text-sm text-muted">
                  No one to invite right now. Follow people who follow you back, or join a plan.
                </p>
              )}
              {!full && inviteStatus === 'ready' && people.length > 0 && (
                <ul className="flex flex-col gap-2">
                  {people.map((p) => (
                    <li key={p.userId} className="flex items-center gap-3">
                      <Avatar name={p.displayName} size={32} />
                      <span className="min-w-0 flex-1 truncate">{p.displayName}</span>
                      <Button className="h-8! px-3 text-xs" onClick={() => invite(p)}>Invite</Button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          <div className="mt-5 flex flex-wrap items-center gap-4">
            {!(isPlan && role === 'host') && (
              <Button variant="ghost" className="h-10! px-4 text-sm" disabled={busy} onClick={leave}>
                {isPlan ? 'Leave plan' : 'Leave group'}
              </Button>
            )}
            {canReport && (
              <button type="button" onClick={() => setReporting(true)} className="text-sm text-muted underline">
                Report
              </button>
            )}
          </div>
          {isPlan && role === 'host' && (
            <p className="mt-3 text-xs text-muted">You’re the host. Cancel the plan from the Plans tab to end it.</p>
          )}
        </section>
      )}

      <div role="log" aria-live="polite" className="flex flex-1 flex-col gap-2 overflow-y-auto px-4 py-4">
        {messages.length === 0 && (
          <p className="m-auto max-w-xs text-center text-sm text-muted">
            {gone
              ? 'No messages are saved on this device.'
              : 'Say hello to the group. Messages are stored only on members’ devices, so people who join later won’t see earlier ones.'}
          </p>
        )}

        {messages.map((m, i) => {
          const prev = messages[i - 1];
          const showName = !m.fromMe && (!prev || prev.fromMe || prev.senderId !== m.senderId);
          return (
            <div key={m.key} className={`flex flex-col ${m.fromMe ? 'items-end' : 'items-start'}`}>
              {showName && (
                <Link to={`/u/${m.senderId}`} className="mb-0.5 px-1 text-xs font-semibold text-muted hover:underline">
                  {m.senderName}
                </Link>
              )}
              <div
                className={`max-w-[80%] whitespace-pre-wrap break-words rounded-2xl px-3.5 py-2 text-[15px] leading-snug ${
                  m.fromMe ? 'rounded-br-md bg-primary text-white' : 'rounded-bl-md border border-line bg-surface'
                }`}
              >
                {m.text}
              </div>
              <div className="mt-0.5 flex items-center gap-2 px-1 text-[11px] text-muted">
                <span>{clockTime(m.sentAt)}</span>
                {m.fromMe && m.state === 'sending' && <span>Sending…</span>}
                {m.fromMe && m.state === 'failed' && (
                  <>
                    <span className="text-error-ink">Not sent: {m.error}</span>
                    <button
                      type="button"
                      onClick={() => retryGroupMessage(m.key)}
                      className="font-semibold text-primary underline"
                    >
                      Retry
                    </button>
                  </>
                )}
              </div>
            </div>
          );
        })}
        <div ref={bottomRef} />
      </div>

      {gone ? (
        <p className="border-t border-line bg-surface px-4 py-4 text-center text-sm text-muted">
          You can’t send messages here any more.
        </p>
      ) : (
        <form onSubmit={submit} className="flex items-end gap-2 border-t border-line bg-surface p-3">
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKeyDown}
            maxLength={2000}
            rows={1}
            aria-label="Message"
            placeholder="Write a message…"
            className="max-h-32 min-h-11 flex-1 resize-none rounded-xl border border-field bg-surface px-3.5 py-2.5 text-base text-ink placeholder:text-muted focus-visible:outline-2 focus-visible:outline-primary"
          />
          <button
            type="submit"
            aria-label="Send"
            disabled={!text.trim()}
            className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-primary text-white transition-colors hover:bg-primary-hover disabled:opacity-50"
          >
            <Send size={18} aria-hidden="true" />
          </button>
        </form>
      )}

      <ReportDialog
        open={reporting}
        onClose={() => setReporting(false)}
        targetType={isPlan ? 'plan' : 'group'}
        targetId={isPlan ? planId : groupId}
        subject={name}
        hint="Chats are stored only on members’ devices, so we can’t see messages. Please describe what happened."
      />
    </main>
  );
}