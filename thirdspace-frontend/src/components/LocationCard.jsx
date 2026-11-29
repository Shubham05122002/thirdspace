import { Link } from 'react-router-dom';
import { MapPin } from 'lucide-react';
import Card from './ui/Card';
import Button from './ui/Button';

export default function LocationCard({ phase, error, busy, request }) {
  if (phase === 'paused') {
    return (
      <Card className="flex flex-col items-start gap-3">
        <MapPin size={28} className="text-primary" aria-hidden="true" />
        <h2 className="font-display text-xl font-semibold">Location sharing is paused</h2>
        <p className="text-sm text-muted">
          You turned location sharing off in Settings, so nearby people, posts and plans are hidden. Turn it
          back on to see what’s around you.
        </p>
        <Link
          to="/settings"
          className="inline-flex h-12 items-center rounded-2xl bg-primary px-5 text-base font-semibold text-white hover:bg-primary-hover"
        >
          Open Settings
        </Link>
      </Card>
    );
  }

  if (phase === 'denied') {
    return (
      <Card className="flex flex-col items-start gap-3">
        <MapPin size={28} className="text-primary" aria-hidden="true" />
        <h2 className="font-display text-xl font-semibold">Location is blocked in your browser</h2>
        <p className="text-sm text-muted">
          To see what’s near you, allow location for this site: open the lock or settings icon in the address
          bar, set Location to Allow, then come back. While it’s blocked we clear your saved location, so
          other people can’t find you in Nearby.
        </p>
        {error && <p role="alert" className="text-sm text-error-ink">{error}</p>}
        <Button variant="ghost" disabled={busy} onClick={request}>
          {busy ? 'Checking…' : 'Try again'}
        </Button>
      </Card>
    );
  }

  return (
    <Card className="flex flex-col items-start gap-3">
      <MapPin size={28} className="text-primary" aria-hidden="true" />
      <h2 className="font-display text-xl font-semibold">Turn on location</h2>
      <p className="text-sm text-muted">
        Nearby people, posts and plans use your approximate location, rounded to about 100 m. Others only
        ever see a distance like “within 1 km”, never where you are.
      </p>
      {error && <p role="alert" className="text-sm text-error-ink">{error}</p>}
      <Button disabled={busy} onClick={request}>
        {busy ? 'Getting your location…' : 'Turn on location'}
      </Button>
    </Card>
  );
}