import { useSearchParams } from 'react-router-dom';
import Nearby from './Nearby';
import Plans from './Plans';

const TABS = [
  { key: 'people', label: 'People' },
  { key: 'plans', label: 'Plans' },
];

export default function NearbyHub() {
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab') === 'plans' ? 'plans' : 'people';

  return (
    <>
      <div className="mx-auto w-full max-w-md px-5 pt-6 md:pt-8">
        <div role="tablist" aria-label="Nearby" className="flex gap-1 rounded-xl bg-track p-1">
          {TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={tab === t.key}
              onClick={() => setParams(t.key === 'plans' ? { tab: 'plans' } : {}, { replace: true })}
              className={`h-9 flex-1 rounded-lg text-sm font-semibold transition-colors ${
                tab === t.key ? 'bg-surface text-ink' : 'text-muted hover:text-ink'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {tab === 'plans' ? <Plans /> : <Nearby />}
    </>
  );
}