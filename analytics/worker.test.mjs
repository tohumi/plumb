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
        return {bind: (...args) => () => s.run(...args), run: () => s.run()};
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
  assert.equal(await send(env, good, '/dashboard'), 404);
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
