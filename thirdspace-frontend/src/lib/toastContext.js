import { createContext, useContext } from 'react';

const noop = () => {};

// The default keeps components safe to render outside the provider
export const ToastContext = createContext({ show: noop, dismiss: noop, success: noop, error: noop });

export const useToast = () => useContext(ToastContext);