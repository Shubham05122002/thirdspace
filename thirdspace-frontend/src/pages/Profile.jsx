import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { CircleAlert, Pencil } from 'lucide-react';
import { auth } from '../firebase';
import { apiFetch } from '../api';
import { useMe } from '../lib/meContext';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import Avatar from '../components/ui/Avatar';
import TagPill from '../components/ui/TagPill';
import Skeleton from '../components/ui/Skeleton';
import InterestPicker, { MIN_INTERESTS } from '../components/InterestPicker';

const MAX_BIO = 160;

const TRAITS = [
  { key: 'extraversion', label: 'Extraversion', hint: 'Energy from being around people' },
  { key: 'agreeableness', label: 'Agreeableness', hint: 'Warmth and trust' },
  { key: 'conscientiousness', label: 'Conscientiousness', hint: 'Organised and thorough' },
  { key: 'neuroticism', label: 'Neuroticism', hint: 'Sensitivity to stress' },
  { key: 'openness', label: 'Openness', hint: 'Curiosity and imagination' },
];

function TagCloud({ hobbies }) {
  const max = Math.max(...hobbies.map((h) => h.weight));

  return (
    <ul className="flex flex-wrap items-baseline gap-x-3.5 gap-y-1.5">
      {hobbies.map((h, i) => (
        <li
          key={h.tag}
          title={`${h.count} mention${h.count === 1 ? '' : 's'}`}
          style={{ fontSize: `${14 + (h.weight / max) * 16}px` }}
          className={`font-display font-semibold leading-tight ${
            i === 0 ? 'text-accent-strong' : i < 3 ? 'text-primary' : 'text-muted'
          }`}
        >
          {h.tag}
        </li>
      ))}
    </ul>
  );
}

export default function Profile() {
  const user = auth.currentUser;
  const { refreshMe } = useMe();

  const [profile, setProfile] = useState(null);
  const [hobbies, setHobbies] = useState([]);
  const [status, setStatus] = useState('loading'); // loading | ready | error

  const [editingInterests, setEditingInterests] = useState(false);
  const [draft, setDraft] = useState([]);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');

  const [editingInfo, setEditingInfo] = useState(false);
  const [usernameDraft, setUsernameDraft] = useState('');
  const [bioDraft, setBioDraft] = useState('');
  const [infoSaving, setInfoSaving] = useState(false);
  const [infoError, setInfoError] = useState('');

  const load = useCallback(async () => {
    try {
      const [profileData, hobbiesData] = await Promise.all([
        apiFetch('/me/profile'),
        apiFetch('/me/hobbies'),
      ]);
      setProfile(profileData);
      setHobbies(hobbiesData.hobbies);
      setStatus('ready');
    } catch (err) {
      console.error('Profile load error:', err);
      setStatus('error');
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const startEditingInterests = () => {
    setDraft(profile.interests);
    setSaveError('');
    setEditingInterests(true);
  };

  const saveInterests = async () => {
    setSaving(true);
    setSaveError('');
    try {
      await apiFetch('/me/interests', {
        method: 'PUT',
        body: JSON.stringify({ interests: draft }),
      });
      await load();
      setEditingInterests(false);
    } catch (err) {
      setSaveError(err.message);
    }
    setSaving(false);
  };

  const startEditingInfo = () => {
    setUsernameDraft(profile.username ?? '');
    setBioDraft(profile.bio ?? '');
    setInfoError('');
    setEditingInfo(true);
  };

  const saveInfo = async () => {
    setInfoSaving(true);
    setInfoError('');
    try {
      const newName = usernameDraft.trim().toLowerCase();
      if (newName !== (profile.username ?? '')) {
        await apiFetch('/me/username', { method: 'PUT', body: JSON.stringify({ username: newName }) });
      }
      if (bioDraft.trim() !== (profile.bio ?? '')) {
        await apiFetch('/me/bio', { method: 'PUT', body: JSON.stringify({ bio: bioDraft }) });
      }
      await Promise.all([load(), refreshMe()]);
      setEditingInfo(false);
    } catch (err) {
      setInfoError(err.message);
    }
    setInfoSaving(false);
  };

  const name = profile?.username ?? 'You';

  return (
    <main className="mx-auto flex w-full max-w-md flex-col gap-4 px-5 py-8 md:py-10">
      <header className="flex items-center gap-4">
        <Avatar name={name} size={56} />
        <div className="min-w-0">
          <h1 className="truncate font-display text-3xl font-bold tracking-tight">{name}</h1>
          <p className="truncate text-sm text-muted">{user.email}</p>
        </div>
      </header>

      <div className="flex gap-5 text-sm font-semibold">
        <Link to={`/u/${user.uid}`} className="text-primary underline">View public profile</Link>
        <Link to="/settings" className="text-primary underline">Settings</Link>
      </div>

      {status === 'loading' && (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-32" />
          <Skeleton className="h-40" />
          <Skeleton className="h-56" />
        </div>
      )}

      {status === 'error' && (
        <div className="flex flex-col items-start gap-3">
          <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
            <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
            Could not load your profile. Check that the server is running.
          </p>
          <Button variant="ghost" onClick={load}>Try again</Button>
        </div>
      )}

      {status === 'ready' && profile && (
        <>
          <Card className="flex flex-col gap-4 p-5">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-xl font-semibold">About you</h2>
              {!editingInfo && (
                <Button variant="ghost" className="h-9 px-3 text-sm" onClick={startEditingInfo}>
                  <span className="flex items-center gap-1.5">
                    <Pencil size={14} aria-hidden="true" /> Edit
                  </span>
                </Button>
              )}
            </div>

            {!editingInfo && (
              <div className="flex flex-col gap-1">
                <p className="font-semibold">{profile.username ?? 'No username yet'}</p>
                <p className={profile.bio ? 'whitespace-pre-wrap break-words' : 'text-muted'}>
                  {profile.bio || 'No bio yet. Tell people a little about yourself.'}
                </p>
              </div>
            )}

            {editingInfo && (
              <>
                <Input
                  label="Username"
                  value={usernameDraft}
                  onChange={(e) => setUsernameDraft(e.target.value)}
                  autoCapitalize="none"
                  spellCheck={false}
                  maxLength={20}
                />
                <div className="flex flex-col gap-1.5">
                  <label htmlFor="bio" className="text-[13px] font-semibold">Bio</label>
                  <textarea
                    id="bio"
                    value={bioDraft}
                    onChange={(e) => setBioDraft(e.target.value)}
                    maxLength={MAX_BIO}
                    rows={3}
                    className="resize-none rounded-xl border border-field bg-surface px-3.5 py-2.5 text-base text-ink focus-visible:outline-2 focus-visible:outline-primary"
                  />
                  <span className="text-xs text-muted">{bioDraft.length}/{MAX_BIO}</span>
                </div>
                <p className="text-xs text-muted">
                  Your username and bio are visible to everyone. You can change your username up to 5 times a day.
                </p>
                {infoError && (
                  <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
                    <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
                    {infoError}
                  </p>
                )}
                <div className="flex gap-3">
                  <Button variant="ghost" className="flex-1" disabled={infoSaving} onClick={() => setEditingInfo(false)}>
                    Cancel
                  </Button>
                  <Button className="flex-[2]" disabled={infoSaving || !usernameDraft.trim()} onClick={saveInfo}>
                    {infoSaving ? 'Saving…' : 'Save'}
                  </Button>
                </div>
              </>
            )}
          </Card>

          <Card className="flex flex-col gap-4 p-5">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-xl font-semibold">Your interests</h2>
              {!editingInterests && (
                <Button variant="ghost" className="h-9 px-3 text-sm" onClick={startEditingInterests}>
                  <span className="flex items-center gap-1.5">
                    <Pencil size={14} aria-hidden="true" /> Edit
                  </span>
                </Button>
              )}
            </div>

            {!editingInterests && (
              <div className="flex flex-wrap gap-1.5">
                {profile.interests.map((tag) => (
                  <TagPill key={tag} shared>{tag}</TagPill>
                ))}
              </div>
            )}

            {editingInterests && (
              <>
                <InterestPicker selected={draft} onChange={setDraft} />
                {saveError && (
                  <p role="alert" className="flex gap-2 rounded-xl bg-error-bg px-3 py-2 text-sm text-error-ink">
                    <CircleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
                    {saveError}
                  </p>
                )}
                <div className="flex gap-3">
                  <Button variant="ghost" className="flex-1" disabled={saving} onClick={() => setEditingInterests(false)}>
                    Cancel
                  </Button>
                  <Button className="flex-[2]" disabled={saving || draft.length < MIN_INTERESTS} onClick={saveInterests}>
                    {saving ? 'Saving…' : 'Save'}
                  </Button>
                </div>
              </>
            )}
          </Card>

          <Card className="flex flex-col gap-4 p-5">
            <div>
              <h2 className="font-display text-xl font-semibold">Your hobby map</h2>
              <p className="mt-1 text-sm text-muted">
                Bigger means more of your interests and stories point there.
              </p>
            </div>
            {hobbies.length === 0 ? (
              <p className="text-muted">Post a story in the Feed to start building your map.</p>
            ) : (
              <TagCloud hobbies={hobbies} />
            )}
          </Card>

          {profile.scores && (
            <Card className="flex flex-col gap-4 p-5">
              <div>
                <h2 className="font-display text-xl font-semibold">Your personality</h2>
                <p className="mt-1 text-sm text-muted">
                  From your onboarding answers. We use it to balance groups, and it is never shown to other people.
                </p>
              </div>
              <ul className="flex flex-col gap-4">
                {TRAITS.map(({ key, label, hint }) => {
                  const score = Number(profile.scores[key] ?? 0);
                  return (
                    <li key={key}>
                      <div className="flex items-baseline justify-between text-sm">
                        <span className="font-semibold">{label}</span>
                        <span className="text-muted">{score.toFixed(1)} / 5</span>
                      </div>
                      <div
                        role="img"
                        aria-label={`${label}: ${score.toFixed(1)} out of 5`}
                        className="mt-1 h-2 rounded-full bg-track"
                      >
                        <div className="h-2 rounded-full bg-primary" style={{ width: `${(score / 5) * 100}%` }} />
                      </div>
                      <p className="mt-1 text-xs text-muted">{hint}</p>
                    </li>
                  );
                })}
              </ul>
            </Card>
          )}
        </>
      )}
    </main>
  );
}