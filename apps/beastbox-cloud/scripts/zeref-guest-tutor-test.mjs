import {randomInt} from 'node:crypto';
import {writeFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';

export function selectRandomModel(models, pickIndex = randomInt) {
  const names = [...new Set((Array.isArray(models) ? models : [])
    .map(item => typeof item === 'string' ? item : item?.name || item?.model)
    .filter(name => typeof name === 'string' && name.trim())
    .map(name => name.trim()))];
  if (!names.length) return null;
  const index = pickIndex(names.length);
  if (!Number.isInteger(index) || index < 0 || index >= names.length) {
    throw new RangeError('Random model index is outside the available catalog.');
  }
  return names[index];
}

const assignment = `Explain the difference between bounded dynamics, contraction, and convergence for
N_(t+1) = sin(p N_t + b_t).
Distinguish p < 1, p = 1, and p > 1. Explain the derivative-based contraction condition,
and give a concrete counterexample showing why boundedness alone does not imply convergence.
Challenge any oversimplified claim. Keep the explanation mathematically precise.`;

function safe(value) {
  return String(value ?? '').replace(/\u0000/g, '').slice(0, 12000);
}

async function main() {
  const report = {
    schema: 'zeref-guest-tutor-run/v1',
    created_at: new Date().toISOString(),
    provider: 'ollama-cloud',
    selection: 'uniform-random-over-live-catalog',
    catalog_count: 0,
    selected_model: null,
    catalog_http_status: null,
    request_http_status: null,
    response: null,
    error: null,
    assignment
  };
  const key = process.env.ZEREFS_TEACHERS;
  if (!key) {
    report.error = 'ZEREFS_TEACHERS secret is not configured for this workflow.';
  } else {
    try {
      const catalog = await fetch('https://ollama.com/api/tags', {
        headers: {Authorization: 'Bearer ' + key},
        signal: AbortSignal.timeout(15000)
      });
      report.catalog_http_status = catalog.status;
      if (!catalog.ok) throw new Error('Model catalog request returned HTTP ' + catalog.status + '.');
      const payload = await catalog.json();
      const models = Array.isArray(payload?.models) ? payload.models : [];
      report.catalog_count = models.length;
      report.selected_model = selectRandomModel(models);
      if (!report.selected_model) throw new Error('The authenticated catalog returned no selectable models.');
      const response = await fetch('https://ollama.com/api/chat', {
        method: 'POST',
        headers: {Authorization: 'Bearer ' + key, 'Content-Type': 'application/json'},
        body: JSON.stringify({
          model: report.selected_model,
          stream: false,
          messages: [
            {role: 'system', content: 'You are a temporary independent mathematics tutor. You are not Zeref. Answer accurately and identify assumptions.'},
            {role: 'user', content: assignment}
          ],
          options: {temperature: 0.2, num_predict: 700}
        }),
        signal: AbortSignal.timeout(90000)
      });
      report.request_http_status = response.status;
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error('Selected model request returned HTTP ' + response.status + ': ' + safe(body?.error || response.statusText));
      report.response = safe(body?.message?.content || body?.response || '');
      if (!report.response) throw new Error('The selected model returned an empty response.');
    } catch (error) {
      report.error = safe(error?.message || error);
    }
  }
  const out = process.env.GUEST_TUTOR_REPORT || 'guest-tutor-report.json';
  await writeFile(out, JSON.stringify(report, null, 2) + '\n', {mode: 0o600});
  const md = [
    '## Zeref guest tutor test',
    '',
    '- Provider: ' + report.provider,
    '- Selection: ' + report.selection,
    '- Available models: ' + report.catalog_count,
    '- Selected model: ' + (report.selected_model || 'none'),
    '- Catalog HTTP: ' + (report.catalog_http_status ?? 'not attempted'),
    '- Tutor HTTP: ' + (report.request_http_status ?? 'not attempted'),
    '- Result: ' + (report.response ? 'response received' : 'no tutor response'),
    '',
    report.response ? '### Guest model response\n\n' + report.response : '### Exact blocker\n\n' + (report.error || 'No response returned.'),
    '',
    '_This is a guest-tutor call only. It does not alter Zeref weights, identity, checkpoints, or diary history._'
  ].join('\n');
  await writeFile('guest-tutor-report.md', md + '\n', {mode: 0o600});
  console.log(JSON.stringify({
    provider: report.provider,
    catalog_count: report.catalog_count,
    selected_model: report.selected_model,
    catalog_http_status: report.catalog_http_status,
    request_http_status: report.request_http_status,
    response_received: Boolean(report.response),
    error: report.error
  }));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  await main();
}
