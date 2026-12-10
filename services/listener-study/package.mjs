// Copy the reviewed service into an independent Sites checkout.
import { copyFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const [kind, project, target, phase] = process.argv.slice(2);
if (!['collector', 'dashboard'].includes(kind) || !/^appgprj_[a-f0-9]+$/.test(project)
    || !target || !['source', 'build'].includes(phase)) throw new Error('Invalid deployment arguments');
const source = dirname(fileURLToPath(import.meta.url));
const manifest = { project_id: project, d1: kind === 'dashboard' ? 'DB' : null, r2: null };
if (phase === 'source') {
  mkdirSync(join(target, '.openai'), { recursive: true });
  writeFileSync(join(target, '.openai', 'hosting.json'), JSON.stringify(manifest) + '\n');
  writeFileSync(join(target, '.gitignore'), 'dist/\n');
  for (const name of ['ballots.mjs', `${kind}.mjs`]) copyFileSync(join(source, name), join(target, name));
  if (kind === 'dashboard') {
    mkdirSync(join(target, 'drizzle', 'meta'), { recursive: true });
    copyFileSync(join(source, '0000_ballots.sql'), join(target, 'drizzle', '0000_ballots.sql'));
    writeFileSync(join(target, 'drizzle', 'meta', '_journal.json'), JSON.stringify({
      version: '7', dialect: 'sqlite', entries: [{ idx: 0, version: '6', when: 1796860800000, tag: '0000_ballots', breakpoints: true }],
    }) + '\n');
  }
} else {
  mkdirSync(join(target, 'dist', 'server'), { recursive: true });
  mkdirSync(join(target, 'dist', '.openai'), { recursive: true });
  copyFileSync(join(target, '.openai', 'hosting.json'), join(target, 'dist', '.openai', 'hosting.json'));
  copyFileSync(join(target, `${kind}.mjs`), join(target, 'dist', 'server', 'index.js'));
  copyFileSync(join(target, 'ballots.mjs'), join(target, 'dist', 'server', 'ballots.mjs'));
}
