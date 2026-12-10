import { json, readBallot } from './ballots.mjs';

const listenerOrigin = 'https://moul1k.github.io';
const cors = {
  'Access-Control-Allow-Origin': listenerOrigin,
  'Access-Control-Allow-Methods': 'POST, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type',
  Vary: 'Origin',
};

export default {
  async fetch(request, env) {
    if (new URL(request.url).pathname !== '/ballots') return json({ error: 'Not found.' }, 404);
    if (request.headers.get('Origin') !== listenerOrigin) return json({ error: 'Origin denied.' }, 403);
    if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors });
    if (request.method !== 'POST') return json({ error: 'Method not allowed.' }, 405, cors);
    let ballot;
    try {
      ballot = await readBallot(request);
    } catch {
      return json({ error: 'Invalid ballot.' }, 400, cors);
    }
    try {
      const response = await fetch(new URL('/intake', env.DASHBOARD_ORIGIN).href, {
        method: 'POST', redirect: 'manual', signal: AbortSignal.timeout(8000),
        headers: {
          'Content-Type': 'application/json',
          'OAI-Sites-Authorization': `Bearer ${env.DASHBOARD_SERVICE_TOKEN}`,
          'X-MuseGraph-Intake': env.INTAKE_SECRET,
        },
        body: JSON.stringify(ballot),
      });
      if (response.ok && (await response.json()).received === true) {
        return json({ received: true }, 200, cors);
      }
      if (response.status === 400 || response.status === 409) {
        return json({ error: 'This ballot could not be accepted.' }, response.status, cors);
      }
      console.warn('Ballot intake upstream status', response.status);
    } catch (error) {
      console.warn('Ballot intake request failed', error?.name);
    }
    return json({ error: 'Submission is temporarily unavailable.' }, 503, cors);
  },
};
