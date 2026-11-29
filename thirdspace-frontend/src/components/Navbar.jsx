import { NavLink, useNavigate } from 'react-router-dom';
import { signOut } from 'firebase/auth';
import { Newspaper, MapPin, MessageCircle, Users, User, LogOut } from 'lucide-react';
import { auth } from '../firebase';
import { useChat } from '../chat/chatContext';

const LINKS = [
  { to: '/feed', label: 'Feed', icon: Newspaper },
  { to: '/nearby', label: 'Nearby', icon: MapPin },
  { to: '/chats', label: 'Chats', icon: MessageCircle },
  { to: '/groups', label: 'Groups', icon: Users },
  { to: '/profile', label: 'Profile', icon: User },
];

const ITEM =
  'flex flex-1 flex-col items-center justify-center gap-0.5 rounded-xl py-2 text-[11px] font-semibold transition-colors md:flex-row md:gap-2 md:text-sm';

export default function Navbar() {
  const navigate = useNavigate();
  const { unread, groupUnread, invites } = useChat();

  // Unread chats, and unread group messages plus waiting invitations
  const badges = { '/chats': unread, '/groups': groupUnread + invites };

  const handleLogout = async () => {
    await signOut(auth);
    navigate('/');
  };

  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-10 border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] md:static md:border-t-0 md:border-b"
    >
      <div className="mx-auto flex max-w-2xl items-center gap-0.5 px-1.5 py-2">
        {LINKS.map(({ to, label, icon: Icon }) => {
          const count = badges[to] ?? 0;
          return (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `${ITEM} ${isActive ? 'bg-primary-soft text-primary-ink' : 'text-muted hover:bg-track'}`
              }
            >
              <span className="relative">
                <Icon size={20} aria-hidden="true" />
                {count > 0 && (
                  <span className="absolute -right-2 -top-1.5 flex min-w-4 items-center justify-center rounded-full bg-accent-strong px-1 text-[10px] font-bold leading-4 text-white">
                    <span aria-hidden="true">{count > 9 ? '9+' : count}</span>
                    <span className="sr-only">{count} new</span>
                  </span>
                )}
              </span>
              {label}
            </NavLink>
          );
        })}
        <button
          type="button"
          onClick={handleLogout}
          aria-label="Log out"
          className="flex size-10 shrink-0 items-center justify-center rounded-xl text-muted transition-colors hover:bg-track"
        >
          <LogOut size={20} aria-hidden="true" />
        </button>
      </div>
    </nav>
  );
}