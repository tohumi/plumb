import {isOwner} from './access.mjs';

// The wire format is canonical ASCII with one decimal digit per counter.
const format = /^\[1,"(7\.3|test)",\[([0-8](?:,[0-8]){14})\]\]$/;
const increment = `INSERT INTO totals (day, release, bucket, n)
  VALUES (date('now'), ?, ?, ?)
  ON CONFLICT (day, release, bucket) DO UPDATE SET n = n + excluded.n`;
const headers = {
  'Cache-Control': 'private, no-store',
  'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
  'Referrer-Policy': 'no-referrer',
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Cross-Origin-Resource-Policy': 'same-origin',
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Strict-Transport-Security': 'max-age=31536000',
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
};
const respond = status => new Response(null, {status, headers});
const types = new Map([
  ['/dashboard', 'text/html'], ['/dashboard/', 'text/html'],
  ['/dashboard/style.css', 'text/css'], ['/dashboard/live.js', 'text/javascript'],
]);
const query = `SELECT day, bucket, n FROM totals WHERE release='7.3'
  AND day BETWEEN date(?, '-89 days') AND date(?) ORDER BY day, bucket`;

async function dashboard(request, env, route, assets) {
  if (request.method !== 'GET') return respond(405);
  if (!await isOwner(request, env)) return respond(403);
  if (route === '/dashboard/api') {
    const asOf = new Date().toISOString();
    const {results, success} = await env.DB.prepare(query).bind(asOf, asOf).all();
    if (!success || !Array.isArray(results)) return respond(503);
    return Response.json({asOf, results}, {headers});
  }
  const page = assets[route === '/dashboard/' ? '/dashboard' : route];
  if (!page) return respond(503);
  return new Response(page, {headers: {...headers, 'Content-Type': types.get(route) + '; charset=utf-8'}});
}

export default {
  async fetch(request, env, assets = {}) {
    try {
      const url = new URL(request.url);
      if (url.origin !== 'https://metrics.tohumi.com' || url.search) return respond(404);
      if (url.pathname === '/' && request.method === 'GET') {
        return new Response(null, {status: 302, headers: {...headers, Location: '/dashboard'}});
      }
      if (types.has(url.pathname) || url.pathname === '/dashboard/api') {
        return await dashboard(request, env, url.pathname, assets);
      }
      if (url.pathname !== '/v1/counts') return respond(404);
      if (request.method !== 'POST') return respond(405);
      if (request.headers.get('content-type') !== 'application/json' ||
          request.headers.has('content-encoding')) return respond(415);
      const length = Number(request.headers.get('content-length'));
      if (length !== 41 && length !== 42) return respond(413);
      if (!(await env.LIMIT.limit({key: 'counts-v1'})).success) return respond(429);
      const body = await request.text();
      const match = format.exec(body);
      if (!match || match[0] !== body || body.length !== length) return respond(400);
      const [, release, digits] = match;
      const counts = digits.split(',').map(Number);
      if (counts.reduce((sum, n) => sum + n, 0) !== 8) return respond(400);
      const statements = [env.DB.prepare("DELETE FROM totals WHERE day < date('now', '-89 days')").bind()];
      counts.forEach((n, i) => {
        if (n) statements.push(env.DB.prepare(increment).bind(release, i, n));
      });
      await env.DB.batch(statements);
      return respond(204);
    } catch {
      return respond(503);
    }
  },
};
