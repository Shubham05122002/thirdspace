import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { ArrowLeft, Ban, Flag, Send, Sparkles, Trash2 } from 'lucide-react';
import { apiFetch } from '../api';
import { useChat } from '../chat/chatContext';
import { clockTime } from '../lib/format';
import Avatar from '../components/ui/Avatar';
import Button from '../components/ui/Button';
import ReportDialog from '../components/ReportDialog';

const HEADER_BUTTON =
  'flex size-10 items-center justify-center rounded-xl text-muted hover:bg-track';

export default function Thread() {
  const { peerId } = useParams();
  const { state } = useLocation();
  const navigate = useNavigate();
  const { db, sendMessage, retryMessage, markRead, acceptRequest, blockUser, deleteConversation } = useChat();

  // null = no conversation yet, undefined = still loading
  const convo = useLiveQuery(() => db.conversations.get(peerId).then((c) => c ?? null), [db, peerId]);
  const stored = useLiveQuery(() => db.messages.where('peerId').equals(peerId).sortBy('sentAt'), [db, peerId]);
  const messages = stored ?? [];

  const [text, setText] = useState('');
  const [fetchedName, setFetchedName] = useState(null);
  const [actionError, setActionError] = useState('');
  const [reporting, setReporting] = useState(false);
  const [ideas, setIdeas] = useState(null);
  const [ideasStatus, setIdeasStatus] = useState('idle'); // idle | loading | error
  const [ideasError, setIdeasError] = useState('');
  const bottomRef = useRef(null);
  const inputRef = useRef(null);

  // Opening a thread from a profile gives us the name; a reload does not, so look it up
  useEffect(() => {
    if (convo !== null || state?.peerName) return;
    apiFetch(`/users/${peerId}/public`)
      .then((p) => setFetchedName(p.displayName))
      .catch(() => {});
  }, [convo, state, peerId]);

  useEffect(() => {
    if (convo?.unread > 0) markRead(peerId);
  }, [convo?.unread, peerId, markRead]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'end' });
  }, [messages.length]);

  const peerName = convo?.peerName ?? state?.peerName ?? fetchedName ?? 'Chat';
  const isRequest = convo?.status === 'request';
  const canSuggest = stored !== undefined && stored.length === 0 && !isRequest;

  const submit = async (e) => {
    e?.preventDefault();
    const trimmed = text.trim();
    if (!trimmed || isRequest) return;
    setText('');
    await sendMessage(peerId, peerName, trimmed);
  };

  const onKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  };

  const loadIdeas = async () => {
    setIdeasStatus('loading');
    setIdeasError('');
    try {
      const data = await apiFetch(`/chat/icebreakers/${peerId}`);
      setIdeas(data.suggestions);
      setIdeasStatus('idle');
    } catch (err) {
      setIdeasError(
        err.status === 429
          ? 'You’ve asked for a lot of openers. Try again in a few minutes.'
          : err.message
      );
      setIdeasStatus('error');
    }
  };

  // Fills the box instead of sending, so you can make it your own first
  const pickIdea = (line) => {
    setText(line);
    inputRef.current?.focus();
  };

  const handleAccept = async () => {
    setActionError('');
    try {
      await acceptRequest(peerId);
    } catch {
      setActionError('Could not accept right now. Try again.');
    }
  };

  const handleBlock = async () => {
    const ok = window.confirm(
      `Block ${peerName}? They won’t be able to message you, and you’ll stop following each other. This deletes this chat from your device.`
    );
    if (!ok) return;
    setActionError('');
    try {
      await blockUser(peerId);
      navigate('/chats');
    } catch {
      setActionError('Could not block right now. Try again.');
    }
  };

  const handleDelete = async () => {
    if (!window.confirm('Delete this chat from your device? This cannot be undone.')) return;
    await deleteConversation(peerId);
    navigate('/chats');
  };

  return (
    <main className="mx-auto flex h-dvh w-full max-w-md flex-col bg-canvas">
      <header className="flex items-center gap-2 border-b border-line bg-surface px-3 py-2.5">
        <Link to="/chats" aria-label="Back to chats" className={HEADER_BUTTON}>
          <ArrowLeft size={20} aria-hidden="true" />
        </Link>
        <Link to={`/u/${peerId}`} className="flex min-w-0 flex-1 items-center gap-3">
          <Avatar name={peerName} size={36} />
          <strong className="truncate">{peerName}</strong>
        </Link>
        <button type="button" onClick={() => setReporting(true)} aria-label="Report this person" className={HEADER_BUTTON}>
          <Flag size={18} aria-hidden="true" />
        </button>
        <button type="button" onClick={handleBlock} aria-label="Block this person" className={HEADER_BUTTON}>
          <Ban size={18} aria-hidden="true" />
        </button>
        <button
          type="button"
          onClick={handleDelete}
          aria-label="Delete this chat from your device"
          className={HEADER_BUTTON}
        >
          <Trash2 size={18} aria-hidden="true" />
        </button>
      </header>

      {isRequest && (
        <div className="border-b border-line bg-accent-soft px-4 py-3 text-sm text-accent-ink">
          <p className="font-semibold">{peerName} wants to chat</p>
          <p className="mt-0.5">
            You don’t follow each other, so this is a message request. Accept to reply.
          </p>
          {actionError && <p role="alert" className="mt-1 font-semibold">{actionError}</p>}
          <div className="mt-3 flex gap-2">
            <Button className="h-9! px-4 text-sm" onClick={handleAccept}>Accept</Button>
            <Button variant="ghost" className="h-9! px-4 text-sm" onClick={handleBlock}>Block</Button>
          </div>
        </div>
      )}

      <div role="log" aria-live="polite" className="flex flex-1 flex-col gap-2 overflow-y-auto px-4 py-4">
        {canSuggest && (
          <div className="m-auto flex w-full max-w-xs flex-col items-center gap-3 text-center">
            <p className="text-sm text-muted">
              Say hello. Messages are stored only on your devices. If you don’t follow each other, this
              arrives as a message request.
            </p>

            {!ideas && (
              <Button
                variant="ghost"
                className="h-10! px-4 text-sm"
                disabled={ideasStatus === 'loading'}
                onClick={loadIdeas}
              >
                <span className="flex items-center gap-1.5">
                  <Sparkles size={14} aria-hidden="true" />
                  {ideasStatus === 'loading' ? 'Thinking…' : 'Suggest an opener'}
                </span>
              </Button>
            )}

            {ideasError && (
              <p role="alert" className="rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
                {ideasError}
              </p>
            )}

            {ideas && (
              <>
                <ul className="flex w-full flex-col gap-2">
                  {ideas.map((line) => (
                    <li key={line}>
                      <button
                        type="button"
                        onClick={() => pickIdea(line)}
                        className="w-full rounded-xl border border-line bg-surface px-3.5 py-2.5 text-left text-sm hover:bg-primary-soft"
                      >
                        {line}
                      </button>
                    </li>
                  ))}
                </ul>
                <p className="text-xs text-muted">Tap one to edit it before sending.</p>
              </>
            )}
          </div>
        )}

        {messages.map((m) => (
          <div key={m.key} className={`flex flex-col ${m.fromMe ? 'items-end' : 'items-start'}`}>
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
                    onClick={() => retryMessage(m.key)}
                    className="font-semibold text-primary underline"
                  >
                    Retry
                  </button>
                </>
              )}
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {isRequest ? (
        <p className="border-t border-line bg-surface px-4 py-4 text-center text-sm text-muted">
          Accept the request to reply.
        </p>
      ) : (
        <form onSubmit={submit} className="flex items-end gap-2 border-t border-line bg-surface p-3">
          <textarea
            ref={inputRef}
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
        targetType="user"
        targetId={peerId}
        subject={peerName}
        hint="Chats are stored only on your devices, so we can’t see them. Please describe what happened."
      />
    </main>
  );
}