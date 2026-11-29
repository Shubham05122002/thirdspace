import { useCallback, useEffect, useMemo, useState } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import { apiFetch } from '../api';
import { chatDb } from '../lib/chatDb';
import { ChatContext } from './chatContext';

const POLL_VISIBLE_MS = 4000;
const POLL_HIDDEN_MS = 15000;
const INVITE_EVERY = 12; // check for group invitations about once a minute

async function pollInbox(db) {
  const { messages } = await apiFetch('/chat/inbox');
  if (messages.length === 0) return;

  await db.transaction('rw', db.conversations, db.messages, async () => {
    for (const m of messages) {
      const key = `${m.senderId}:${m.msgId}`;
      if (await db.messages.get(key)) continue; // already stored (duplicate delivery)

      const sentAt = Date.parse(m.sentAt) || Date.now();
      await db.messages.add({
        key,
        msgId: m.msgId,
        peerId: m.senderId,
        fromMe: false,
        text: m.text,
        sentAt,
        state: 'sent',
      });

      const existing = await db.conversations.get(m.senderId);
      const newest = !existing || sentAt >= existing.lastAt;
      await db.conversations.put({
        peerId: m.senderId,
        peerName: m.senderName,
        status: m.kind === 'chat' || existing?.status === 'chat' ? 'chat' : 'request',
        lastText: newest ? m.text : existing.lastText,
        lastAt: newest ? sentAt : existing.lastAt,
        unread: (existing?.unread ?? 0) + 1,
      });
    }
  });

  // Only after everything is safely stored on this device does the server delete its copy
  await apiFetch('/chat/ack', {
    method: 'POST',
    body: JSON.stringify({ ids: messages.map((m) => m.id) }),
  });
}

async function pollGroupInbox(db) {
  const { messages } = await apiFetch('/me/group-inbox');
  if (messages.length === 0) return;

  await db.transaction('rw', db.groupConvos, db.groupMessages, async () => {
    for (const m of messages) {
      const key = `${m.groupId}:${m.senderId}:${m.msgId}`;
      if (await db.groupMessages.get(key)) continue;

      const sentAt = Date.parse(m.sentAt) || Date.now();
      await db.groupMessages.add({
        key,
        msgId: m.msgId,
        groupId: m.groupId,
        senderId: m.senderId,
        senderName: m.senderName,
        fromMe: false,
        text: m.text,
        sentAt,
        state: 'sent',
      });

      const existing = await db.groupConvos.get(m.groupId);
      const newest = !existing || sentAt >= existing.lastAt;
      await db.groupConvos.put({
        groupId: m.groupId,
        name: m.groupName,
        kind: m.kind,
        lastText: newest ? `${m.senderName}: ${m.text}` : existing.lastText,
        lastAt: newest ? sentAt : existing.lastAt,
        unread: (existing?.unread ?? 0) + 1,
      });
    }
  });

  await apiFetch('/me/group-ack', {
    method: 'POST',
    body: JSON.stringify({ ids: messages.map((m) => m.id) }),
  });
}

async function deliver(db, key) {
  const msg = await db.messages.get(key);
  if (!msg) return;

  await db.messages.update(key, { state: 'sending', error: null });
  try {
    await apiFetch('/chat/messages', {
      method: 'POST',
      body: JSON.stringify({ msgId: msg.msgId, recipientId: msg.peerId, text: msg.text }),
    });
    await db.messages.update(key, { state: 'sent' });
  } catch (err) {
    await db.messages.update(key, { state: 'failed', error: err.message });
  }
}

async function deliverGroup(db, key) {
  const msg = await db.groupMessages.get(key);
  if (!msg) return;

  await db.groupMessages.update(key, { state: 'sending', error: null });
  try {
    await apiFetch(`/groups/${msg.groupId}/messages`, {
      method: 'POST',
      body: JSON.stringify({ msgId: msg.msgId, text: msg.text }),
    });
    await db.groupMessages.update(key, { state: 'sent' });
  } catch (err) {
    await db.groupMessages.update(key, {
      state: 'failed',
      error: err.status === 404 ? 'You’re no longer in this group.' : err.message,
    });
  }
}

export default function ChatProvider({ uid, children }) {
  const db = useMemo(() => (uid ? chatDb(uid) : null), [uid]);
  const [inviteCount, setInviteCount] = useState(0);

  const refreshInvites = useCallback(async () => {
    try {
      const data = await apiFetch('/me/group-invites');
      setInviteCount(data.invites.length);
    } catch {
      // keep the last known count
    }
  }, []);

  useEffect(() => {
    if (!db) return undefined;

    let stopped = false;
    let running = false;
    let timer;
    let ticks = 0;

    const tick = async () => {
      if (running || stopped) return;
      running = true;
      // One failing request must not stop the others, so each is settled separately
      await Promise.allSettled([
        pollInbox(db),
        pollGroupInbox(db),
        ticks % INVITE_EVERY === 0 ? refreshInvites() : null,
      ]);
      ticks += 1;
      running = false;
      if (!stopped) timer = setTimeout(tick, document.hidden ? POLL_HIDDEN_MS : POLL_VISIBLE_MS);
    };

    const onVisible = () => {
      if (!document.hidden) {
        clearTimeout(timer);
        tick();
      }
    };

    // A message left 'sending' by a closed tab will never finish on its own
    Promise.all([
      db.messages
        .filter((m) => m.state === 'sending')
        .modify({ state: 'failed', error: 'Interrupted. Tap to retry.' }),
      db.groupMessages
        .filter((m) => m.state === 'sending')
        .modify({ state: 'failed', error: 'Interrupted. Tap to retry.' }),
    ])
      .catch(() => {})
      .then(tick);

    document.addEventListener('visibilitychange', onVisible);
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [db, refreshInvites]);

  const unread = useLiveQuery(
    async () =>
      db ? (await db.conversations.toArray()).reduce((n, c) => n + (c.unread || 0), 0) : 0,
    [db],
    0
  );

  const groupUnread = useLiveQuery(
    async () =>
      db ? (await db.groupConvos.toArray()).reduce((n, c) => n + (c.unread || 0), 0) : 0,
    [db],
    0
  );

  // ---- 1:1 chats

  const sendMessage = useCallback(
    async (peerId, peerName, text) => {
      const msgId = crypto.randomUUID();
      const sentAt = Date.now();
      const key = `${uid}:${msgId}`;

      // Local first: the message shows up instantly and survives a failed delivery
      await db.transaction('rw', db.conversations, db.messages, async () => {
        await db.messages.add({ key, msgId, peerId, fromMe: true, text, sentAt, state: 'sending' });
        const existing = await db.conversations.get(peerId);
        await db.conversations.put({
          peerId,
          peerName: peerName || existing?.peerName || 'Chat',
          status: 'chat',
          lastText: text,
          lastAt: sentAt,
          unread: existing?.unread ?? 0,
        });
      });
      await deliver(db, key);
    },
    [db, uid]
  );

  const retryMessage = useCallback((key) => deliver(db, key), [db]);

  const markRead = useCallback((peerId) => db.conversations.update(peerId, { unread: 0 }), [db]);

  const deleteConversation = useCallback(
    (peerId) =>
      db.transaction('rw', db.conversations, db.messages, async () => {
        await db.messages.where('peerId').equals(peerId).delete();
        await db.conversations.delete(peerId);
      }),
    [db]
  );

  const acceptRequest = useCallback(
    async (peerId) => {
      await apiFetch(`/chat/accept/${peerId}`, { method: 'PUT' });
      await db.conversations.update(peerId, { status: 'chat' });
    },
    [db]
  );

  const blockUser = useCallback(
    async (peerId) => {
      await apiFetch(`/chat/block/${peerId}`, { method: 'PUT' });
      await deleteConversation(peerId);
    },
    [deleteConversation]
  );

  const unblockUser = useCallback(
    (peerId) => apiFetch(`/chat/block/${peerId}`, { method: 'DELETE' }),
    []
  );

  // ---- group and plan chats

  const sendGroupMessage = useCallback(
    async (groupId, groupName, kind, text) => {
      const msgId = crypto.randomUUID();
      const sentAt = Date.now();
      const key = `${groupId}:${uid}:${msgId}`;

      await db.transaction('rw', db.groupConvos, db.groupMessages, async () => {
        await db.groupMessages.add({
          key,
          msgId,
          groupId,
          senderId: uid,
          senderName: 'You',
          fromMe: true,
          text,
          sentAt,
          state: 'sending',
        });
        const existing = await db.groupConvos.get(groupId);
        await db.groupConvos.put({
          groupId,
          name: groupName || existing?.name || 'Group',
          kind: kind || existing?.kind || 'group',
          lastText: `You: ${text}`,
          lastAt: sentAt,
          unread: existing?.unread ?? 0,
        });
      });
      await deliverGroup(db, key);
    },
    [db, uid]
  );

  const retryGroupMessage = useCallback((key) => deliverGroup(db, key), [db]);

  const markGroupRead = useCallback((groupId) => db.groupConvos.update(groupId, { unread: 0 }), [db]);

  const deleteGroupConversation = useCallback(
    (groupId) =>
      db.transaction('rw', db.groupConvos, db.groupMessages, async () => {
        await db.groupMessages.where('groupId').equals(groupId).delete();
        await db.groupConvos.delete(groupId);
      }),
    [db]
  );

  const value = useMemo(
    () => ({
      uid,
      db,
      unread,
      groupUnread,
      invites: db ? inviteCount : 0,
      refreshInvites,
      sendMessage,
      retryMessage,
      markRead,
      deleteConversation,
      acceptRequest,
      blockUser,
      unblockUser,
      sendGroupMessage,
      retryGroupMessage,
      markGroupRead,
      deleteGroupConversation,
    }),
    [
      uid,
      db,
      unread,
      groupUnread,
      inviteCount,
      refreshInvites,
      sendMessage,
      retryMessage,
      markRead,
      deleteConversation,
      acceptRequest,
      blockUser,
      unblockUser,
      sendGroupMessage,
      retryGroupMessage,
      markGroupRead,
      deleteGroupConversation,
    ]
  );

  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}