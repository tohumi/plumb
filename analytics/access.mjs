// Validate the Access app assertion again at the Worker. Never authorize from email headers.
const algorithm = {name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256'};
const utf8 = new TextDecoder('utf-8', {fatal: true});
const encoder = new TextEncoder();
let cached;

function bytes(value) {
  if (!/^[A-Za-z0-9_-]+$/.test(value)) throw Error('Malformed token');
  return Uint8Array.from(atob(value.replaceAll('-', '+').replaceAll('_', '/')), c => c.charCodeAt(0));
}

async function signingKey(issuer, kid) {
  const now = Date.now();
  if (cached?.issuer !== issuer || now >= cached.until ||
      (!cached.keys.has(kid) && now >= cached.refresh)) {
    const response = await fetch(issuer + '/cdn-cgi/access/certs', {
      // Workers without fetch_redirect_error reject 'error' before sending the request.
      redirect: 'manual', signal: AbortSignal.timeout(5000),
    });
    if (response.status !== 200) throw Error('Signing keys unavailable');
    const {keys} = await response.json();
    const verified = new Map();
    for (const key of keys) {
      if (key.kty === 'RSA' && key.alg === 'RS256' && key.use === 'sig' && key.kid) {
        verified.set(key.kid, await crypto.subtle.importKey('jwk', key, algorithm, false, ['verify']));
      }
    }
    cached = {issuer, keys: verified, until: now + 300000, refresh: now + 30000};
  }
  return cached.keys.get(kid);
}

export async function isOwner(request, env) {
  const token = request.headers.get('Cf-Access-Jwt-Assertion');
  if (!token || token.length > 16384 || !env.OWNER_DIGEST || !env.ACCESS_AUD ||
      !/^https:\/\/[a-z0-9-]+\.cloudflareaccess\.com$/.test(env.ACCESS_ISSUER)) return false;
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return false;
    const [header, data, signature] = parts;
    const {alg, kid, crit} = JSON.parse(utf8.decode(bytes(header)));
    if (alg !== 'RS256' || typeof kid !== 'string' || !kid || crit !== undefined) return false;
    const key = await signingKey(env.ACCESS_ISSUER, kid);
    if (!key || !await crypto.subtle.verify(algorithm, key, bytes(signature), encoder.encode(header + '.' + data))) {
      return false;
    }
    const p = JSON.parse(utf8.decode(bytes(data)));
    const now = Math.floor(Date.now() / 1000);
    if (p.iss !== env.ACCESS_ISSUER || p.type !== 'app' || typeof p.sub !== 'string' || !p.sub ||
        !Array.isArray(p.aud) || !p.aud.includes(env.ACCESS_AUD) || typeof p.email !== 'string' ||
        ![p.iat, p.exp, p.nbf].every(Number.isSafeInteger) || p.exp <= now || p.nbf > now ||
        p.iat > now || p.exp <= p.iat || p.exp - p.iat > 1860) return false;
    const digest = await crypto.subtle.digest('SHA-256', encoder.encode(p.email.toLowerCase()));
    return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('') === env.OWNER_DIGEST;
  } catch {
    return false;
  }
}
