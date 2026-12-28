// Produce cf Build Output v1 without a bundler or additional packages.
import {mkdir, writeFile, copyFile, readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const id = process.env.PLUMB_D1_ID;
if (!/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(id)) throw Error('Set PLUMB_D1_ID');
const root = '.cloudflare/output/v1';
const dir = root + '/workers/default';
const {ACCESS_ISSUER, ACCESS_AUD, OWNER_DIGEST} = process.env;
if (!/^https:\/\/[a-z0-9-]+\.cloudflareaccess\.com$/.test(ACCESS_ISSUER) ||
    ![ACCESS_AUD, OWNER_DIGEST].every(value => /^[a-f0-9]{64}$/.test(value))) {
  throw Error('Missing or invalid Access configuration');
}
const config = {
  name: 'plumb-counts', compatibilityDate: '2026-06-01',
  workersDev: false, previewUrls: false, domains: ['metrics.tohumi.com'],
  logpush: false,
  observability: {enabled: false, logs: {enabled: false, invocationLogs: false, persist: false},
                  traces: {enabled: false, persist: false}},
  env: {
    ACCESS_ISSUER: {type: 'text', value: ACCESS_ISSUER},
    ACCESS_AUD: {type: 'text', value: ACCESS_AUD},
    OWNER_DIGEST: {type: 'text', value: OWNER_DIGEST},
    DB: {type: 'd1', id},
    LIMIT: {type: 'rate-limit', namespace: '73001', simple: {limit: 20, period: 60}},
  },
  manifest: {type: 'complete', mainModule: 'index.mjs',
    modules: {'index.mjs': {type: 'esm'}, 'worker.mjs': {type: 'esm'}, 'access.mjs': {type: 'esm'}}},
};
await mkdir(dir + '/bundle', {recursive: true});
await writeFile(root + '/config.json', JSON.stringify({buildContext: {isPreview: false}}));
await writeFile(dir + '/worker.config.json', JSON.stringify(config), {mode: 0o600});
for (const name of ['worker.mjs','access.mjs']) {
  await copyFile(fileURLToPath(new URL(name, import.meta.url)), dir + '/bundle/' + name);
}
const assets = {};
for (const [route,file] of Object.entries({
  '/dashboard':'live.html','/dashboard/style.css':'live.css','/dashboard/live.js':'live.js',
})) assets[route] = await readFile(new URL(file, import.meta.url),'utf8');
await writeFile(dir + '/bundle/index.mjs', `import worker from './worker.mjs';
const assets = ${JSON.stringify(assets)};
export default {fetch(request, env) {return worker.fetch(request, env, assets)}};
`);
