import { createContext, useContext } from 'react';

export const MeContext = createContext({ username: null, bio: '', refreshMe: async () => {} });

export const useMe = () => useContext(MeContext);