import { createContext, useContext } from 'react';

const noop = async () => {};

// The defaults keep components safe to render outside the provider
export const NotificationContext = createContext({ unread: 0, refresh: noop, clear: () => {} });

export const useNotifications = () => useContext(NotificationContext);