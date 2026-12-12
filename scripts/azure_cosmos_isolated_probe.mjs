#!/usr/bin/env node
import { createHmac, createHash, randomUUID } from 'node:crypto';

const endpoint = process.env.AZURE_COSMOS_ENDPOINT;
const key = process.env.AZURE_COSMOS_KEY;
const approval = process.env.BEASTBOX_COSMOS_PROBE_APPROVAL;
const expectedApproval = 'YES_ISOLATED_COSMOS_CREATE_READ_DELETE';
const runId = String(process.env.GITHUB_RUN_ID || 'manual').replace(/[^a-zA-Z0-9-]/g, '').slice(0, 40);
const suffix = randomUUID().replaceAll('-', '').slice(0, 12);
const dbId = 'bb-verify-' + runId + '-' + suffix;
const containerId = 'probe';
const partitionValue = 'verification-only';
const payload = {
  id: 'probe-' + suffix,
  probeId: partitionValue,
  schema: 'beastbox-cosmos-isolated-probe-v1',
  runId,
  nonce: randomUUID(),
  content: 'Synthetic verification record. No user, creature, or production data.'
};
const digest = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');
const safeError = error => ({
  status: Number.isInteger(error?.status) ? error.status : null,
  code: /^[A-Za-z][A-Za-z0-9]{0,79}$/.test(error?.code || '') ? error.code : null,
  operation: typeof error?.operation === 'string' ? error.operation : null
});

if (approval !== expectedApproval) throw new Error('ISOLATED_PROBE_APPROVAL_MISSING');
if (!endpoint || !key) throw new Error('COSMOS_CREDENTIALS_MISSING');
const base = new URL(endpoint);
if (base.protocol !== 'https:' || !base.hostname.endsWith('.documents.azure.com')) {
  throw new Error('COSMOS_ENDPOINT_INVALID');
}
const keyBytes = Buffer.from(key, 'base64');
if (keyBytes.length < 32) throw new Error('COSMOS_KEY_INVALID');

function authHeader(verb, resourceType, resourceLink, date) {
  const text = verb.toLowerCase() + '\n' + resourceType.toLowerCase() + '\n' +
    resourceLink + '\n' + date.toLowerCase() + '\n\n';
  const signature = createHmac('sha256', keyBytes).update(text, 'utf8').digest('base64');
  return encodeURIComponent('type=master&ver=1.0&sig=' + signature);
}
async function request(method, path, resourceType, resourceLink, body, extraHeaders = {}) {
  const date = new Date().toUTCString();
  const headers = {
    authorization: authHeader(method, resourceType, resourceLink, date),
    'x-ms-date': date,
    'x-ms-version': '2018-12-31',
    accept: 'application/json',
    ...extraHeaders
  };
  if (body !== undefined) headers['content-type'] = 'application/json';
  const response = await fetch(new URL(path, base.toString().endsWith('/') ? base : new URL(base.toString() + '/')), {
    method, headers, body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(20000)
  });
  const text = await response.text();
  let data = {};
  try { data = text ? JSON.parse(text) : {}; } catch {}
  if (!response.ok) {
    const error = new Error('COSMOS_HTTP_' + response.status);
    error.status = response.status;
    error.code = data.code;
    error.operation = method.toUpperCase() + ' ' + resourceType;
    throw error;
  }
  return { data, headers: response.headers };
}
const receipt = {
  schema: 'beastbox-azure-cosmos-isolated-write-probe-v1',
  status: 'RUNNING',
  endpoint_host: base.hostname,
  database_id: dbId,
  container_id: containerId,
  throughput_ru_per_second: 400,
  synthetic_record_sha256: digest(payload),
  database_created: false,
  container_created: false,
  item_created: false,
  readback_matches: false,
  item_deleted: false,
  database_deleted: false,
  production_data_touched: 0,
  provider_jobs_submitted: 0,
  model_calls: 0
};
let databaseMayExist = false;
let itemMayExist = false;
try {
  const db = await request('POST', 'dbs', 'dbs', '', { id: dbId }, { 'x-ms-offer-throughput': '400' });
  databaseMayExist = true;
  receipt.database_created = true;
  const collLink = 'dbs/' + dbId;
  await request('POST', 'dbs/' + dbId + '/colls', 'colls', collLink, {
    id: containerId,
    partitionKey: { paths: ['/probeId'], kind: 'Hash', version: 2 }
  });
  receipt.container_created = true;
  const docsLink = collLink + '/colls/' + containerId;
  await request('POST', 'dbs/' + dbId + '/colls/' + containerId + '/docs',
    'docs', docsLink, payload, {
      'x-ms-documentdb-partitionkey': JSON.stringify([partitionValue]),
      'x-ms-documentdb-is-upsert': 'false'
    });
  itemMayExist = true;
  receipt.item_created = true;
  const read = await request('GET', 'dbs/' + dbId + '/colls/' + containerId + '/docs/' + payload.id,
    'docs', docsLink + '/docs/' + payload.id, undefined, {
      'x-ms-documentdb-partitionkey': JSON.stringify([partitionValue])
    });
  const actual = Object.fromEntries(Object.keys(payload).map(key => [key, read.data[key]]));
  receipt.readback_matches = digest(actual) === digest(payload);
  if (!receipt.readback_matches) throw new Error('COSMOS_READBACK_MISMATCH');
  await request('DELETE', 'dbs/' + dbId + '/colls/' + containerId + '/docs/' + payload.id,
    'docs', docsLink + '/docs/' + payload.id, undefined, {
      'x-ms-documentdb-partitionkey': JSON.stringify([partitionValue])
    });
  itemMayExist = false;
  receipt.item_deleted = true;
  receipt.status = 'PASSED';
} catch (error) {
  receipt.status = 'FAILED';
  receipt.error = safeError(error);
} finally {
  if (databaseMayExist) {
    try {
      await request('DELETE', 'dbs/' + dbId, 'dbs', 'dbs/' + dbId);
      receipt.database_deleted = true;
    } catch (error) {
      receipt.cleanup_error = safeError(error);
      receipt.status = 'CLEANUP_FAILED';
    }
  } else {
    receipt.database_deleted = true;
  }
  receipt.item_may_remain_before_database_cleanup = itemMayExist;
}
console.log('COSMOS_ISOLATED_PROBE=' + JSON.stringify(receipt));
if (receipt.status !== 'PASSED' || !receipt.database_deleted || !receipt.item_deleted) process.exitCode = 1;
