import { useState, useEffect, useCallback } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { CircleAlert } from 'lucide-react';
import { apiFetch } from '../api';
import { useChat } from '../chat/chatContext';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Avatar from '../components/ui/Avatar';
import TagPill from '../components/ui/TagPill';
import Skeleton from '../components/ui/Skeleton';
import FollowButton from '../components/FollowButton';
import ReportDialog from '../components/ReportDialog';

function Stat({ to, value, label }) {
  return (
    <Link to={to} className="flex flex-col items-center rounded-xl px-3 py-1 hover:bg-track">
      <span className="font-display text-xl font-bold">{value}</span>
      <span className="text-xs text-muted">{label}</span>
    </Link>
  );
}

export default function PublicProfile() {
  const { userId } = useParams();
  const navigate = useNavigate();
  const { blockUser, unblockUser } = useChat();
  const [profile, setProfile] = useState(null);
  const [status, setStatus] = useState('loading'); // loading | ready | notfound | error
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const [reporting, setReporting] = useState(false);

  const load = useCallback(async () => {
    setStatus('loading');
    try {
      setProfile(await apiFetch(`/users/${userId}/public`));
      setStatus('ready');
    } catch (err) {
      setStatus(err.status === 404 ? 'notfound' : 'error');
    }
  }, [userId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleFollowChange = (result) =>
    setProfile((p) => ({
      ...p,
      isFollowing: result.isFollowing,
      followerCount: result.followerCount,
    }));

  const toggleBlock = async () => {
    if (
      !profile.isBlocked &&
      !window.confirm(
        `Block ${profile.displayName}? They won’t be able to message you, and you’ll stop following each other.`
      )
    ) {
      return;
    }
    setBusy(true);
    setActionError('');
    try {
      if (profile.isBlocked) await unblockUser(userId);
      else await blockUser(userId);
      setProfile(await apiFetch(`/users/${userId}/public`));
    } catch {
      setActionError('Could not update the block. Try again.');
    }
    setBusy(false);
  };

  return (
    <main className="mx-auto flex w-full max-w-md flex-col gap-4 px-5 py-8 md:py-10">
      {status === 'loading' && (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-28" />
          <Skeleton className="h-32" />
        </div>
      )}

      {status === 'notfound' && (
        <Card className="text-center text-muted">This person could not be found.</Card>
      )}

      {status === 'error' && (
        <div className="flex flex-col items-start gap-3">
          <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
            <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
            Could not load this profile. Check that the server is running.
          </p>
          <Button variant="ghost" onClick={load}>Try again</Button>
        </div>
      )}

      {status === 'ready' && profile && (
        <>
          <header className="flex items-center gap-4">
            <Avatar name={profile.displayName} size={64} />
            <div className="min-w-0 flex-1">
              <h1 className="truncate font-display text-3xl font-bold tracking-tight">
                {profile.displayName}
              </h1>
              {profile.isSelf && <p className="text-sm text-muted">This is you</p>}
              {!profile.isSelf && profile.followsYou && <p className="text-sm text-muted">Follows you</p>}
            </div>
          </header>

          {profile.bio && <p className="whitespace-pre-wrap break-words leading-relaxed">{profile.bio}</p>}

          <div className="flex items-center justify-between">
            <div className="flex gap-2">
              <Stat to={`/u/${userId}/followers`} value={profile.followerCount} label="Followers" />
              <Stat to={`/u/${userId}/following`} value={profile.followingCount} label="Following" />
            </div>
            {profile.isSelf && (
              <Link to="/profile" className="text-sm font-semibold text-primary underline">
                Edit profile
              </Link>
            )}
          </div>

          {!profile.isSelf && !profile.isBlocked && (
            <div className="flex items-start gap-2">
              <FollowButton userId={userId} following={profile.isFollowing} onChange={handleFollowChange} />
              <Button
                variant="ghost"
                className="h-10! px-4 text-sm"
                onClick={() => navigate(`/chats/${userId}`, { state: { peerName: profile.displayName } })}
              >
                Message
              </Button>
            </div>
          )}

          {!profile.isSelf && profile.isBlocked && (
            <Card className="flex flex-col items-start gap-3 p-4">
              <p className="text-sm text-muted">You blocked this person. They can’t message you.</p>
              <Button variant="ghost" className="h-10! px-4 text-sm" disabled={busy} onClick={toggleBlock}>
                Unblock
              </Button>
            </Card>
          )}

          {actionError && (
            <p role="alert" className="rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
              {actionError}
            </p>
          )}

          <Card className="flex flex-col gap-3 p-5">
            <h2 className="font-display text-xl font-semibold">Interests</h2>
            <div className="flex flex-wrap gap-1.5">
              {profile.interests.map((tag) => (
                <TagPill key={tag} shared>{tag}</TagPill>
              ))}
            </div>
          </Card>

          {!profile.isSelf && (
            <div className="flex gap-5 text-sm text-muted">
              {!profile.isBlocked && (
                <button type="button" disabled={busy} onClick={toggleBlock} className="underline disabled:opacity-50">
                  Block {profile.displayName}
                </button>
              )}
              <button type="button" onClick={() => setReporting(true)} className="underline">
                Report
              </button>
            </div>
          )}

          <ReportDialog
            open={reporting}
            onClose={() => setReporting(false)}
            targetType="user"
            targetId={userId}
            subject={profile.displayName}
          />
        </>
      )}
    </main>
  );
}