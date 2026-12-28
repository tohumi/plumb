import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import test from 'node:test';
import worker from './worker.mjs';

const schema = readFileSync(new URL('schema.sql', import.meta.url), 'utf8');
const good = '[1,"7.3",[1,0,0,0,0,0,0,0,0,0,0,0,7,0,0]]';
function fixture() {
  const db = new DatabaseSync(':memory:');
  db.exec(schema);
  const env = {
    DB: {
      prepare(sql) {
        const s = db.prepare(sql);
        return {bind: (...args) => Object.assign(() => s.run(...args), {
          all: () => ({success: true, results: s.all(...args)}),
        })};
      },
      async batch(statements) {
        db.exec('BEGIN');
        try {
          for (const run of statements) run();
          db.exec('COMMIT');
        } catch (error) {
          db.exec('ROLLBACK');
          throw error;
        }
      },
    },
    LIMIT: {async limit({key}) {
      assert.equal(key, 'counts-v1');
      return {success: true};
    }},
  };
  return {db, env};
}

async function send(env, body = good, path = '/v1/counts', headers = {}) {
  const request = new Request('https://metrics.tohumi.com' + path, {
    method: 'POST', body, headers: {'content-type': 'application/json', 'content-length': String(body.length), ...headers},
  });
  const response = await worker.fetch(request, env);
  assert.equal(await response.text(), '');
  return response.status;
}

test('concurrent increments store only aggregate cells and isolate synthetic data', async () => {
  const {db, env} = fixture();
  const responses = await Promise.all(Array.from({length: 12}, () => send(env)));
  assert.ok(responses.every(s => s === 204));
  assert.equal(await send(env, good.replace('7.3','test')), 204);
  assert.deepEqual(db.prepare("SELECT * FROM totals WHERE release='7.3' ORDER BY bucket").all()
    .map(row => [row.bucket, row.n]), [[0, 12], [12, 84]]);
  assert.deepEqual(db.prepare('PRAGMA table_info(totals)').all().map(row => row.name), ['day','release','bucket','n']);
  db.close();
});

test('strict input, unavailable storage and no public reads', async () => {
  const {db, env} = fixture();
  for (const body of ['', good + ' ', good.replace('7.3','7.4'), good.replace('[1,','[2,'),
    good.replace('7,0,0]]','6,0,0]]'), good.replace('7,0,0]]','9,0,0]]'), '{"path":"private"}']) {
    assert.ok([400,413].includes(await send(env, body)));
  }
  assert.equal(await send(env, good, '/v1/counts?foo=1'), 404);
  assert.equal(await send(env, good, '/dashboard'), 405);
  assert.equal(await send(env, good, undefined, {'content-type':'text/plain'}), 415);
  assert.equal(await send(env, good, undefined, {'content-encoding':'gzip'}), 415);
  assert.equal((await worker.fetch(new Request('https://metrics.tohumi.com/v1/counts'), env)).status, 405);
  assert.equal(await send({...env, LIMIT:{limit: () => ({success:false})}}), 429);
  assert.equal(await send({...env, DB:undefined}), 503);
  assert.equal(db.prepare('SELECT count(*) AS n FROM totals').get().n, 0);
  db.close();
});

test('each batch prunes data older than the last 90 UTC dates', async () => {
  const {db, env} = fixture();
  db.exec("INSERT INTO totals VALUES(date('now','-90 days'),'test',0,1),(date('now','-89 days'),'test',0,2)");
  assert.equal(await send(env), 204);
  assert.equal(db.prepare("SELECT sum(n) AS n FROM totals WHERE release='test'").get().n, 2);
  db.close();
});

test('only the fixed collector is public, private routes fail closed before accessing D1', async () => {
  const root = 'https://metrics.tohumi.com';
  const redirect = await worker.fetch(new Request(root), {});
  assert.equal(redirect.status, 302);
  assert.equal(redirect.headers.get('location'), '/dashboard');
  for (const path of ['/dashboard','/dashboard/','/dashboard/api','/dashboard/style.css','/dashboard/live.js']) {
    const response = await worker.fetch(new Request(root+path), {});
    assert.equal(response.status,403);
    assert.equal(await response.text(),'');
    assert.match(response.headers.get('cache-control'),/no-store/);
  }
});

test('verify issuer, owner, audience, expiry and protected aggregates using local WebCrypto fixtures', async t => {
  const {env, db} = fixture();
  t.after(()=>db.close());
  const origin = 'https://metrics.tohumi.com';
  const issuer = 'https://test-org.cloudflareaccess.com';
  const email = 'reader@example.invalid';
  const now = Math.floor(Date.now()/1000);
  const encode = s => Buffer.from(JSON.stringify(s)).toString('base64url');
  const algorithm = {name:'RSASSA-PKCS1-v1_5',hash:'SHA-256'};
  const keys = await crypto.subtle.generateKey({...algorithm,modulusLength:2048,
    publicExponent:new Uint8Array([1,0,1])},true,['sign','verify']);
  const pub = await crypto.subtle.exportKey('jwk',keys.publicKey);
  const claims = {type:'app',iss:issuer,sub:'local-user',aud:['local-app'],email,iat:now-2,exp:now+1200,nbf:now-2};
  Object.assign(env,{ACCESS_AUD:'local-app',ACCESS_ISSUER:issuer,
    OWNER_DIGEST:Buffer.from(await crypto.subtle.digest('SHA-256',Buffer.from(email))).toString('hex')});
  let redirect = true;
  t.mock.method(globalThis,'fetch',async (url,options)=>{
    assert.equal(url,issuer+'/cdn-cgi/access/certs');
    assert.equal(options.redirect,'manual');
    const jwks = {keys:[{...pub,kid:'fixture',use:'sig'}]};
    if (redirect) return Response.json(jwks,{status:302,headers:{Location:'https://other.invalid/'}});
    return Response.json(jwks);
  });
  async function request(changes={},path='/dashboard/api'){
    const data=encode({alg:'RS256',kid:'fixture'})+'.'+encode({...claims,...changes});
    const signature=await crypto.subtle.sign(algorithm,keys.privateKey,Buffer.from(data));
    const headers={'Cf-Access-Jwt-Assertion':data+'.'+Buffer.from(signature).toString('base64url')};
    return worker.fetch(new Request(origin+path,{headers}),env,{'/dashboard':'page'});
  }
  assert.equal((await request()).status,403);
  redirect = false;
  assert.equal((await request()).status,200);
  for(const changes of [{email:'other@example.invalid'},{iss:'https://other.invalid'},{aud:['other-app']},
      {exp:now-1},{nbf:now+600},{type:'org'},{sub:''},{exp:now+86400}]){
    assert.equal((await request(changes)).status,403);
  }
  const page=await request({},'/dashboard');
  assert.equal(await page.text(),'page');
  assert.match(page.headers.get('content-security-policy'),/frame-ancestors 'none'/);
  await send(env,good.replace('7.3','test'));
  await send(env);
  db.exec("INSERT INTO totals VALUES(date('now','-90 days'),'7.3',0,8)");
  const response=await request();
  assert.equal(response.status,200);
  assert.equal(response.headers.get('access-control-allow-origin'),null);
  assert.deepEqual((await response.json()).results.map(r=>[r.bucket,r.n]),[[0,1],[12,7]]);
});
