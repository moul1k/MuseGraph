import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';

import collector from './collector.mjs';
import dashboard from './dashboard.mjs';

const key = { study: 'pilot', trials: [{ id: 't01', passage: 'clip01', whole_track: 'clip02' }] };
const ballot = { study: 'pilot', session: '0bb8a345-851d-4000-aa71-6b48207abb17', responses: [
  { id: 't01', order: ['clip02', 'clip01'], choice: 'b' },
] };
const origin = 'https://moul1k.github.io';
const dashboardOrigin = 'https://dashboard.invalid';
const collectorOrigin = 'https://collector.invalid';

test('collector forwards writes, dashboard isolates reads and retries do not duplicate ballots', async (t) => {
  const db = new DatabaseSync(':memory:');
  t.after(() => db.close());
  db.exec(readFileSync(new URL('./0000_ballots.sql', import.meta.url), 'utf8'));
  const env = { INTAKE_SECRET: 'test-intake', ORGANIZER_EMAIL: 'owner@example.test', STUDY_KEY: JSON.stringify(key), DB: {
    prepare(sql) {
      const statement = db.prepare(sql);
      return {
        bind(...args) {
          return { async run() { return { meta: statement.run(...args) }; }, async first() { return statement.get(...args); } };
        },
        async all() { return { results: statement.all() }; },
      };
    },
  } };
  const request = (path, options) => dashboard.fetch(new Request(dashboardOrigin + path, options), env);
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(String(url), dashboardOrigin + '/intake');
    assert.equal(options.headers['OAI-Sites-Authorization'], 'Bearer test-service');
    return request('/intake', options);
  });
  const submit = (payload, from = origin) => collector.fetch(new Request(collectorOrigin + '/ballots', {
    method: 'POST', headers: { Origin: from, 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  }), { DASHBOARD_ORIGIN: dashboardOrigin, DASHBOARD_SERVICE_TOKEN: 'test-service', INTAKE_SECRET: env.INTAKE_SECRET });

  assert.equal((await submit(ballot, 'https://unknown.invalid')).status, 403);
  assert.equal((await submit({ ...ballot, responses: [] })).status, 400);
  assert.deepEqual(await (await submit(ballot)).json(), { received: true });
  assert.equal((await submit(ballot)).status, 200);
  assert.equal((await submit({ ...ballot, responses: [{ ...ballot.responses[0], choice: 'a' }] })).status, 409);
  for (const path of ['/', '/export']) {
    assert.equal((await request(path)).status, 401);
    assert.equal((await request(path, { headers: { 'oai-authenticated-user-email': 'unknown@example.test' } })).status, 403);
  }
  const owner = { headers: { 'oai-authenticated-user-email': env.ORGANIZER_EMAIL } };
  assert.match(await (await request('/', owner)).text(), /100\.0%/);
  assert.deepEqual(await (await request('/export', owner)).json(), [ballot]);
  assert.equal((await request('/intake', { method: 'POST', body: JSON.stringify(ballot) })).status, 403);
});
