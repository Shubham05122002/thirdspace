import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiFetch } from '../api';
import { formatDay, formatWhen } from '../lib/format';
import Card from './ui/Card';

export default function PlansPreview({ radius }) {
  const [plans, setPlans] = useState([]);

  useEffect(() => {
    let cancelled = false;
    apiFetch(`/plans?radius=${radius}&matchOnly=true&excludeMine=true&limit=2`)
      .then((data) => {
        if (!cancelled) setPlans(data.plans);
      })
      .catch(() => {
        if (!cancelled) setPlans([]); // a failed preview should never get in the way of the feed
      });
    return () => {
      cancelled = true;
    };
  }, [radius]);

  if (plans.length === 0) return null;

  return (
    <Card className="flex flex-col gap-3 p-4">
      <h2 className="font-display text-lg font-semibold">Plans near you that match your interests</h2>
      <ul className="flex flex-col gap-2">
        {plans.map((p) => (
          <li key={p.id}>
            <Link
              to="/nearby?tab=plans"
              className="block rounded-xl border border-line px-3.5 py-2.5 hover:bg-primary-soft"
            >
              <span className="block text-[15px] font-medium">{p.text}</span>
              <span className="text-xs text-muted">
                {p.authorName} · {p.distanceLabel} ·{' '}
                {p.startsAt ? formatWhen(p.startsAt) : `Flexible, until ${formatDay(p.expiresAt)}`}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <Link to="/nearby?tab=plans" className="text-sm font-semibold text-primary underline">
        See all plans
      </Link>
    </Card>
  );
}