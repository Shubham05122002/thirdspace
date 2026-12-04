// Source hygiene checks (item 2 and part of item 5).
//
// `it.fails(...)` marks work that is not done yet: the test is expected to fail today.
// When you finish the item the test starts passing, vitest reports it as a failure,
// and that is your cue to change `it.fails` to `it`.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const SRC = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(SRC, '..');

function appSourceFiles(dir = SRC) {
  const files = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...appSourceFiles(full));
    } else if (/\.(js|jsx)$/.test(entry.name) && !/\.(test|spec)\./.test(entry.name)) {
      files.push(full);
    }
  }
  return files;
}

const read = (file) => fs.readFileSync(file, 'utf8');
const rel = (file) => path.relative(ROOT, file).split(path.sep).join('/');

describe('source hygiene', () => {
  // item 2
  it.fails('has no console.log left in app source', () => {
    const offenders = appSourceFiles()
      .filter((file) => /\bconsole\.log\s*\(/.test(read(file)))
      .map(rel);
    expect(offenders).toEqual([]);
  });

  it('never logs the firebase config or any token', () => {
    const offenders = appSourceFiles()
      .filter((file) => /console\.\w+\([^)]*(firebaseConfig|idToken|getIdToken|token)/i.test(read(file)))
      .map(rel);
    // firebase.js logs firebaseConfig today, so it is allowed to be the only offender
    // until item 2 is done; any NEW file logging secrets fails this test right away.
    expect(offenders.filter((f) => f !== 'src/firebase.js')).toEqual([]);
  });
});

describe('environment variables', () => {
  const envExample = read(path.join(ROOT, '.env.example'));
  const documented = new Set(
    envExample
      .split(/\r?\n/)
      .filter((line) => line.includes('=') && !line.trim().startsWith('#'))
      .map((line) => line.split('=')[0].trim()),
  );

  const usedInSource = () => {
    const used = new Set();
    for (const file of appSourceFiles()) {
      for (const match of read(file).matchAll(/import\.meta\.env\.(VITE_[A-Z0-9_]+)/g)) {
        used.add(match[1]);
      }
    }
    return used;
  };

  // item 5: VITE_API_URL is used in api.js but missing from .env.example
  it.fails('documents every VITE_ variable the app reads in .env.example', () => {
    const undocumented = [...usedInSource()].filter((name) => !documented.has(name));
    expect(undocumented).toEqual([]);
  });

  it('does not document variables the app no longer reads', () => {
    const used = usedInSource();
    const stale = [...documented].filter((name) => !used.has(name));
    expect(stale).toEqual([]);
  });

  it('keeps real values out of .env.example', () => {
    for (const line of envExample.split(/\r?\n/)) {
      if (!line.includes('=') || line.trim().startsWith('#')) continue;
      const value = line.split('=').slice(1).join('=').trim();
      expect(value, line).not.toMatch(/AIza[0-9A-Za-z_-]{35}/);
      expect(value, line).not.toMatch(/^[0-9]{6,}$/); // looks like a real sender id
    }
  });

  it('ignores local .env files in git', () => {
    const ignoreFiles = [
      path.join(ROOT, '.gitignore'),
      path.join(ROOT, '..', '.gitignore'),
    ].filter((file) => fs.existsSync(file));
    const rules = ignoreFiles.flatMap((file) => read(file).split(/\r?\n/).map((l) => l.trim()));
    const ignoresEnv = rules.some((rule) => ['.env', '.env.*', '*.local', '.env.local'].includes(rule));
    expect(ignoresEnv).toBe(true);
  });
});
