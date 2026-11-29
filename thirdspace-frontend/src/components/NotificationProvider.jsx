import { useCallback, useEffect, useMemo, useState } from 'react';
import { apiFetch } from '../api';
import { useChat } from '../chat/chatContext';
import { NotificationContext } from '../lib/notificationContext';

const POLL_VISIBLE_MS = 15000;
const POLL_HIDDEN_MS = 60000;

export default function NotificationProvider({ uid, children }) {
  const [unread, setUnread] = useState(0);
  const { unread: chatUnread, groupUnread } = useChat();

  const refresh = useCallback(async () => {
    try {
      const data = await apiFetch('/me/notifications/unread');
      setUnread(data.unread);
    } catch {
      // keep the last known count
    }
  }, []);

  useEffect(() => {
    if (!uid) {
      setUnread(0);
      return undefined;
    }

    let stopped = false;
    let timer;

    const tick = async () => {
      await refresh();
      if (!stopped) timer = setTimeout(tick, document.hidden ? POLL_HIDDEN_MS : POLL_VISIBLE_MS);
    };
    const onVisible = () => {
      if (!document.hidden) {
        clearTimeout(timer);
        tick();
      }
    };

    tick();
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [uid, refresh]);

  // Tab title: everything waiting for you, like "(3) ThirdSpace"
  useEffect(() => {
    const total = unread + chatUnread + groupUnread;
    document.title = total > 0 ? `(${total}) ThirdSpace` : 'ThirdSpace';
  }, [unread, chatUnread, groupUnread]);

  const value = useMemo(() => ({ unread, refresh, clear: () => setUnread(0) }), [unread, refresh]);

  return <NotificationContext.Provider value={value}>{children}</NotificationContext.Provider>;
}