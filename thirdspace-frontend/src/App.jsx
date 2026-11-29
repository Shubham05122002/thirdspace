import { useCallback, useEffect, useMemo, useState } from 'react';
import { BrowserRouter, Routes, Route, useLocation, Navigate } from 'react-router-dom';
import { onAuthStateChanged, signOut } from 'firebase/auth';
import { auth } from './firebase';
import { apiFetch } from './api';
import { MeContext } from './lib/meContext';
import ChatProvider from './chat/ChatProvider';
import Login from './pages/Login';
import Onboarding from './pages/Onboarding';
import ChooseUsername from './pages/ChooseUsername';
import Feed from './pages/Feed';
import NearbyHub from './pages/NearbyHub';
import Chats from './pages/Chats';
import Thread from './pages/Thread';
import Groups from './pages/Groups';
import GroupThread from './pages/GroupThread';
import Profile from './pages/Profile';
import Settings from './pages/Settings';
import PublicProfile from './pages/PublicProfile';
import FollowList from './pages/FollowList';
import Navbar from './components/Navbar';
import VerifyEmailBanner from './components/VerifyEmailBanner';
import OfflineBanner from './components/OfflineBanner';
import ToastProvider from './components/ToastProvider';
import Button from './components/ui/Button';
import Notifications from './pages/Notifications';
import NotificationProvider from './components/NotificationProvider';
import LocationWatcher from './components/LocationWatcher';

function Layout({ user, onboarded, hasUsername, onOnboarded }) {
  const { pathname } = useLocation();
  // Chat threads are full screen, with their own header and composer
  const fullScreen =
    ['/', '/onboarding', '/username'].includes(pathname) ||
    pathname.startsWith('/chats/') ||
    pathname.startsWith('/groups/');

  const guard = (element) => {
    if (!user) return <Navigate to="/" />;
    if (!onboarded) return <Navigate to="/onboarding" />;
    if (!hasUsername) return <Navigate to="/username" />;
    return element;
  };

  const home = !onboarded ? '/onboarding' : !hasUsername ? '/username' : '/feed';

  return (
    <>
      <OfflineBanner />
      {user && onboarded && hasUsername && <LocationWatcher />}
      {user && !fullScreen && <VerifyEmailBanner key={user.uid} user={user} />}
      {!fullScreen && <Navbar />}
      <div className={fullScreen ? '' : 'pb-24 md:pb-0'}>
        <Routes>
          <Route path="/" element={user ? <Navigate to={home} /> : <Login />} />
          <Route
            path="/onboarding"
            element={
              !user ? <Navigate to="/" /> :
              onboarded ? <Navigate to="/feed" /> :
              <Onboarding onComplete={onOnboarded} />
            }
          />
          <Route
            path="/username"
            element={
              !user ? <Navigate to="/" /> :
              !onboarded ? <Navigate to="/onboarding" /> :
              hasUsername ? <Navigate to="/feed" /> :
              <ChooseUsername />
            }
          />
          <Route path="/feed" element={guard(<Feed />)} />
          <Route path="/nearby" element={guard(<NearbyHub />)} />
          <Route path="/chats" element={guard(<Chats />)} />
          <Route path="/chats/:peerId" element={guard(<Thread />)} />
          <Route path="/groups" element={guard(<Groups />)} />
          <Route path="/groups/:groupId" element={guard(<GroupThread />)} />
          <Route path="/profile" element={guard(<Profile />)} />
          <Route path="/settings" element={guard(<Settings />)} />
          <Route path="/notifications" element={guard(<Notifications />)} />
          <Route path="/u/:userId" element={guard(<PublicProfile />)} />
          <Route path="/u/:userId/:tab" element={guard(<FollowList />)} />
        </Routes>
      </div>
    </>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [onboarded, setOnboarded] = useState(false);
  const [me, setMe] = useState({ username: null, bio: '' });
  const [loading, setLoading] = useState(true);
  const [profileError, setProfileError] = useState('');

  const loadMe = useCallback(async () => {
    const data = await apiFetch('/me/profile');
    setOnboarded(data.onboarded);
    setMe({ username: data.username ?? null, bio: data.bio ?? '' });
  }, []);

  useEffect(() => {
    const unsubscribe = onAuthStateChanged(auth, async (currentUser) => {
      setLoading(true);
      setUser(currentUser);
      setProfileError('');

      if (currentUser) {
        try {
          await loadMe();
        } catch (err) {
          console.error('Could not load profile', err);
          setProfileError(err.message);
        }
      } else {
        setOnboarded(false);
        setMe({ username: null, bio: '' });
      }
      setLoading(false);
    });
    return unsubscribe;
  }, [loadMe]);

  const meValue = useMemo(
    () => ({ ...me, refreshMe: () => loadMe().catch(() => {}) }),
    [me, loadMe]
  );

  if (loading) return <div className="p-6 text-muted">Loading…</div>;

  if (user && profileError) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 px-7">
        <h1 className="font-display text-2xl font-bold">Something went wrong</h1>
        <p role="alert" className="text-muted">{profileError}</p>
        <div className="flex gap-3">
          <Button onClick={() => window.location.reload()}>Try again</Button>
          <Button variant="ghost" onClick={() => signOut(auth)}>Log out</Button>
        </div>
      </main>
    );
  }

  return (
    <ToastProvider>
      <MeContext.Provider value={meValue}>
        <ChatProvider uid={user && onboarded ? user.uid : null}>
          <NotificationProvider uid={user && onboarded ? user.uid : null}>
            <BrowserRouter>
              <Layout
                user={user}
                onboarded={onboarded}
                hasUsername={Boolean(me.username)}
                onOnboarded={() => {
                  setMe({ username: null, bio: '' });
                  setOnboarded(true);
                }}
              />
            </BrowserRouter>
          </NotificationProvider>
        </ChatProvider>
      </MeContext.Provider>
    </ToastProvider>
  );
}