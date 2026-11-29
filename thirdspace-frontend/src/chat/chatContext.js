import { createContext, useContext } from 'react';

const noop = async () => {};

// The defaults keep components safe to render before chat has started
export const ChatContext = createContext({
  unread: 0,
  groupUnread: 0,
  invites: 0,
  refreshInvites: noop,
});

export const useChat = () => useContext(ChatContext);