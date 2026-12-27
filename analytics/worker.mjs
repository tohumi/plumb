// The wire format is canonical ASCII with one decimal digit per counter.
const format = /^\[1,"(7\.3|test)",\[([0-8](?:,[0-8]){14})\]\]$/;
const increment = `INSERT INTO totals (day, release, bucket, n)
  VALUES (date('now'), ?, ?, ?)
  ON CONFLICT (day, release, bucket) DO UPDATE SET n = n + excluded.n`;
const respond = status => new Response(null, {status, headers: {'Cache-Control': 'no-store'}});

export default {
  async fetch(request, env) {
    try {
      const url = new URL(request.url);
      if (url.origin !== 'https://metrics.tohumi.com' || url.pathname !== '/v1/counts' || url.search) return respond(404);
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
