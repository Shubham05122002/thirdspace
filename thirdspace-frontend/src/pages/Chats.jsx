import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { MessageCircle } from 'lucide-react';
import { useChat } from '../chat/chatContext';
import { timeAgo } from '../lib/format';
import Card from '../components/ui/Card';
import Avatar from '../components/ui/Avatar';

const TABS = [
  { key: 'chat', label: 'Chats' },
  { key: 'request', label: 'Requests' },
];

export default function Chats() {
  const { db } = useChat();
  const [tab, setTab] = useState('chat');

  const conversations = useLiveQuery(() => db.conversations.orderBy('lastAt').reverse().toArray(), [db]);
  const all = conversations ?? [];
  const counts = {
    chat: all.filter((c) => c.status === 'chat').length,
    request: all.filter((c) => c.status === 'request').length,
  };
  const shown = all.filter((c) => c.status === tab);

  return (
    <main className="mx-auto flex w-full max-w-md flex-col gap-4 px-5 py-8 md:py-10">
      <header>
        <h1 className="font-display text-3xl font-bold tracking-tight">Chats</h1>
        <p className="mt-1 text-sm text-muted">
          Messages are stored only on this device. Clearing your browser data deletes them.
        </p>
      </header>

      <div role="tablist" className="flex gap-1 rounded-xl bg-track p-1">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            onClick={() => setTab(t.key)}
            className={`h-9 flex-1 rounded-lg text-sm font-semibold transition-colors ${
              tab === t.key ? 'bg-surface text-ink' : 'text-muted hover:text-ink'
            }`}
          >
            {t.label} ({counts[t.key]})
          </button>
        ))}
      </div>

      {conversations && shown.length === 0 && (
        <Card className="flex flex-col items-center gap-2 text-center text-muted">
          <MessageCircle size={28} className="text-primary" aria-hidden="true" />
          {tab === 'chat'
            ? 'No chats yet. Open someone’s profile from Nearby and say hello.'
            : 'No message requests.'}
        </Card>
      )}

      <ul className="flex flex-col gap-3">
        {shown.map((c) => (
          <li key={c.peerId}>
            <Link
              to={`/chats/${c.peerId}`}
              className="flex items-center gap-3 rounded-[20px] border border-line bg-surface p-4 hover:bg-primary-soft"
            >
              <Avatar name={c.peerName} size={44} />
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline justify-between gap-2">
                  <strong className="truncate">{c.peerName}</strong>
                  <span className="shrink-0 text-xs text-muted">{timeAgo(c.lastAt)}</span>
                </div>
                <p className={`truncate text-sm ${c.unread ? 'font-semibold text-ink' : 'text-muted'}`}>
                  {c.lastText}
                </p>
              </div>
              {c.unread > 0 && (
                <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-accent-strong text-xs font-bold text-white">
                  <span aria-hidden="true">{c.unread > 9 ? '9+' : c.unread}</span>
                  <span className="sr-only">{c.unread} unread</span>
                </span>
              )}
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}