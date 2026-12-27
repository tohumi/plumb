// Produce cf Build Output v1 without a bundler or additional packages.
import {mkdir, writeFile, copyFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const id = process.env.PLUMB_D1_ID;
if (!/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(id)) throw Error('Set PLUMB_D1_ID');
const root = '.cloudflare/output/v1';
const dir = root + '/workers/default';
const config = {
  name: 'plumb-counts', compatibilityDate: '2026-06-01',
  workersDev: false, previewUrls: false, domains: ['metrics.tohumi.com'],
  logpush: false,
  observability: {enabled: false, logs: {enabled: false, invocationLogs: false, persist: false},
                  traces: {enabled: false, persist: false}},
  env: {
    DB: {type: 'd1', id},
    LIMIT: {type: 'rate-limit', namespace: '73001', simple: {limit: 20, period: 60}},
  },
  manifest: {type: 'complete', mainModule: 'worker.mjs', modules: {'worker.mjs': {type: 'esm'}}},
};
await mkdir(dir + '/bundle', {recursive: true});
await writeFile(root + '/config.json', JSON.stringify({buildContext: {isPreview: false}}));
await writeFile(dir + '/worker.config.json', JSON.stringify(config));
await copyFile(fileURLToPath(new URL('worker.mjs', import.meta.url)), dir + '/bundle/worker.mjs');
