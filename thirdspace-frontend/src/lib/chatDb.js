import Dexie from 'dexie';

const databases = new Map();

// One database per account, so two people sharing a browser never see each other's chats
export function chatDb(uid) {
  if (!databases.has(uid)) {
    const db = new Dexie(`thirdspace-chat-${uid}`);
    db.version(1).stores({
      conversations: 'peerId, lastAt',
      messages: 'key, peerId, [peerId+sentAt]',
    });
    db.version(2).stores({
      conversations: 'peerId, lastAt',
      messages: 'key, peerId, [peerId+sentAt]',
      groupConvos: 'groupId, lastAt',
      groupMessages: 'key, groupId, [groupId+sentAt]',
    });
    databases.set(uid, db);
  }
  return databases.get(uid);
}

// Used when an account is deleted: removes the chat history from this device
export async function deleteChatDb(uid) {
  const db = chatDb(uid);
  db.close();
  await db.delete();
  databases.delete(uid);
}