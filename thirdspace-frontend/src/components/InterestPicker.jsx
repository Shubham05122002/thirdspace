import { useState } from 'react';
import Button from './ui/Button';

export const MIN_INTERESTS = 3;
const MAX_INTERESTS = 20;

const INTEREST_GROUPS = {
  Outdoors: ['hiking', 'cycling', 'camping', 'running', 'gardening'],
  'Food & drink': ['cooking', 'baking', 'coffee', 'restaurants'],
  Creative: ['photography', 'painting', 'music', 'writing', 'pottery'],
  'Games & screens': ['gaming', 'board games', 'movies', 'anime'],
  Active: ['fitness', 'yoga', 'swimming', 'dancing'],
  Social: ['travel', 'reading', 'volunteering', 'language exchange'],
};

function Chip({ selected, onClick, children }) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onClick}
      className={`rounded-full border px-3.5 py-1.5 text-sm font-medium transition-colors ${
        selected
          ? 'border-primary bg-primary text-white'
          : 'border-field bg-surface text-ink hover:bg-primary-soft'
      }`}
    >
      {children}
    </button>
  );
}

export default function InterestPicker({ selected, onChange }) {
  const [custom, setCustom] = useState('');
  const known = new Set(Object.values(INTEREST_GROUPS).flat());
  const customTags = selected.filter((t) => !known.has(t));
  const full = selected.length >= MAX_INTERESTS;

  const toggle = (tag) => {
    if (selected.includes(tag)) onChange(selected.filter((t) => t !== tag));
    else if (!full) onChange([...selected, tag]);
  };

  const addCustom = () => {
    const tag = custom.trim().toLowerCase().slice(0, 40);
    if (tag && !selected.includes(tag) && !full) onChange([...selected, tag]);
    setCustom('');
  };

  return (
    <div className="flex flex-col gap-5">
      {Object.entries(INTEREST_GROUPS).map(([group, tags]) => (
        <section key={group} className="flex flex-col gap-2">
          <h3 className="text-[13px] font-semibold uppercase tracking-wide text-muted">{group}</h3>
          <div className="flex flex-wrap gap-2">
            {tags.map((tag) => (
              <Chip key={tag} selected={selected.includes(tag)} onClick={() => toggle(tag)}>
                {tag}
              </Chip>
            ))}
          </div>
        </section>
      ))}

      {customTags.length > 0 && (
        <section className="flex flex-col gap-2">
          <h3 className="text-[13px] font-semibold uppercase tracking-wide text-muted">Yours</h3>
          <div className="flex flex-wrap gap-2">
            {customTags.map((tag) => (
              <Chip key={tag} selected onClick={() => toggle(tag)}>{tag}</Chip>
            ))}
          </div>
        </section>
      )}

      <div className="flex gap-2">
        <input
          value={custom}
          onChange={(e) => setCustom(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), addCustom())}
          placeholder="Add your own…"
          aria-label="Add your own interest"
          className="h-12 flex-1 rounded-xl border border-field bg-surface px-3.5 text-base text-ink placeholder:text-muted focus-visible:outline-2 focus-visible:outline-primary"
        />
        <Button variant="ghost" onClick={addCustom} className="h-12">Add</Button>
      </div>

      <p className="text-xs text-muted">
        {selected.length} selected (minimum {MIN_INTERESTS}, maximum {MAX_INTERESTS})
      </p>
    </div>
  );
}