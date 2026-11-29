import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Flag, MessageCircle, Users } from 'lucide-react';
import { apiFetch } from '../api';
import { useToast } from '../lib/toastContext';
import { formatDay, formatWhen, timeUntil } from '../lib/format';
import Card from './ui/Card';
import Button from './ui/Button';
import Avatar from './ui/Avatar';
import TagPill from './ui/TagPill';

function whenText(plan) {
  if (plan.startsAt) {
    const started = new Date(plan.startsAt).getTime() <= Date.now();
    return started
      ? `Started ${formatWhen(plan.startsAt)}`
      : `${formatWhen(plan.startsAt)} (${timeUntil(plan.startsAt)})`;
  }
  return `Flexible, until ${formatDay(plan.expiresAt)}`;
}

function spotsText(plan) {
  const going = `${plan.joinedCount} going`;
  if (plan.spots == null) return going;
  if (plan.spotsLeft === 0) return `${going} · Full`;
  return `${going} · ${plan.spotsLeft} spot${plan.spotsLeft === 1 ? '' : 's'} left`;
}

export default function PlanCard({ plan, onChange, onRemove, onReport }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [showPeople, setShowPeople] = useState(false);

  const full = plan.spotsLeft === 0 && !plan.joined;
  const canSeePeople = (plan.isMine || plan.joined) && plan.participants.length > 0;
  const hasChat = plan.joined || (plan.isMine && plan.joinedCount > 0);

  const join = async () => {
    setBusy(true);
    try {
      const result = await apiFetch(`/plans/${plan.id}/join`, { method: 'PUT' });
      onChange({ ...plan, ...result });
    } catch (err) {
      toast.error(err.message || 'Could not join this plan.');
      if (err.status === 404) onRemove(plan.id);
      if (err.status === 409) onChange({ ...plan, spotsLeft: 0 });
    }
    setBusy(false);
  };

  const leave = async () => {
    setBusy(true);
    try {
      const result = await apiFetch(`/plans/${plan.id}/join`, { method: 'DELETE' });
      onChange({ ...plan, ...result });
      setShowPeople(false);
    } catch (err) {
      toast.error(err.message || 'Could not leave this plan.');
      if (err.status === 404) onRemove(plan.id);
    }
    setBusy(false);
  };

  const cancel = async () => {
    if (!window.confirm('Cancel this plan? People who joined will no longer see it.')) return;
    setBusy(true);
    try {
      await apiFetch(`/plans/${plan.id}`, { method: 'DELETE' });
      onRemove(plan.id);
      toast.success('Plan cancelled.');
    } catch (err) {
      toast.error(err.message || 'Could not cancel this plan.');
      setBusy(false);
    }
  };

  return (
    <Card className="flex flex-col gap-3 p-4">
      <div className="flex items-center gap-3">
        <Link to={`/u/${plan.authorId}`} className="flex min-w-0 flex-1 items-center gap-3">
          <Avatar name={plan.authorName} size={40} />
          <div className="min-w-0">
            <strong className="block truncate text-[15px]">
              {plan.isMine ? 'You' : plan.authorName}
            </strong>
            <span className="text-xs text-muted">{plan.distanceLabel ?? 'Your plan'}</span>
          </div>
        </Link>
        {!plan.isMine && onReport && (
          <button
            type="button"
            onClick={() => onReport(plan)}
            aria-label="Report this plan"
            className="flex size-9 shrink-0 items-center justify-center rounded-xl text-muted hover:bg-track"
          >
            <Flag size={18} aria-hidden="true" />
          </button>
        )}
      </div>

      <p className="whitespace-pre-wrap break-words text-[17px] font-medium leading-snug">{plan.text}</p>

      <div className="flex flex-col gap-0.5 text-sm text-muted">
        <span>{whenText(plan)}</span>
        <span>{spotsText(plan)}</span>
      </div>

      {plan.tags.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {plan.tags.map((tag) => (
            <TagPill key={tag} shared={plan.matchTags.includes(tag)}>{tag}</TagPill>
          ))}
        </div>
      )}

      {canSeePeople && (
        <div>
          <button
            type="button"
            aria-expanded={showPeople}
            onClick={() => setShowPeople((s) => !s)}
            className="flex items-center gap-1.5 text-sm font-semibold text-primary underline"
          >
            <Users size={14} aria-hidden="true" />
            Who’s going ({plan.participants.length})
          </button>
          {showPeople && (
            <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
              {plan.participants.map((p) => (
                <li key={p.userId}>
                  <Link to={`/u/${p.userId}`} className="hover:underline">{p.displayName}</Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {hasChat && (
        <Link
          to={`/groups/plan-${plan.id}`}
          className="inline-flex items-center gap-1.5 self-start text-sm font-semibold text-primary underline"
        >
          <MessageCircle size={14} aria-hidden="true" />
          Open group chat
        </Link>
      )}

      <div className="flex items-center gap-3">
        {plan.isMine ? (
          <Button variant="ghost" className="h-10! px-4 text-sm" disabled={busy} onClick={cancel}>
            Cancel plan
          </Button>
        ) : plan.joined ? (
          <>
            <span className="text-sm font-semibold text-primary-ink">You’re in</span>
            <Button variant="ghost" className="h-10! px-4 text-sm" disabled={busy} onClick={leave}>
              Leave
            </Button>
          </>
        ) : (
          <Button className="h-10! px-5 text-sm" disabled={busy || full} onClick={join}>
            {full ? 'Full' : 'I’m in'}
          </Button>
        )}
      </div>
    </Card>
  );
}