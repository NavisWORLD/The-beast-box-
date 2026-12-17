import {writeFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';

export function selectRandomModel(models, pickIndex = () => 0) {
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

export function evaluateTutorResponse(value) {
  const text = String(value ?? '').toLowerCase();
  const checks = {
    sineBound: /sin/.test(text) && (/\[-1\\s*,\\s*1\]/.test(text) || /between -1 and 1/.test(text)),
    derivative: /derivative/.test(text) && /cos\\s*\\(/.test(text) && /\\bp\\b/.test(text),
    pBelowOne: /p\\s*<\\s*1/.test(text) && /contraction/.test(text),
    pEqualsOne: /p\\s*=\\s*1/.test(text) && /(not|no|cannot|does not|doesn't)/.test(text) && /contraction/.test(text),
    pAboveOne: /(p\\s*>\\s*1|\\|p\\|\\s*>\\s*1)/.test(text) && /(not|no|cannot|does not|doesn't)/.test(text) && /global/.test(text),
    varyingInputCounterexample: /b[_\\s{]*t/.test(text) && /alternat/.test(text) && /pi\\s*\\/\\s*2/.test(text) && /(-1|minus one)/.test(text) && /(not converg|does not converg|nonconverg)/.test(text)
  };
  const missing = Object.entries(checks).filter(([, passed]) => !passed).map(([name]) => name);
  const rejectedClaims = [
    /boundedness.{0,100}(equivalent|implies).{0,60}converg/,
    /\\|n[_\\s{]*\\{?t\\+1\\}?\\s*-\\s*n[_\\s{]*t\\|.{0,40}<.{0,30}\\|n[_\\s{]*\\{?t\\+1\\}?\\s*-\\s*n[_\\s{]*t\\|/,
    /bounded.{0,80}means.{0,50}convergent/
  ].some(pattern => pattern.test(text));
  return {accepted: missing.length === 0 && !rejectedClaims, missing, rejectedClaims, checks};
}

const assignment = `Explain the difference between bounded dynamics, contraction, and convergence for
N_(t+1) = sin(p N_t + b_t).
Distinguish p < 1, p = 1, and p > 1. Explain the derivative-based contraction condition,
and give a concrete counterexample showing why boundedness alone does not imply convergence.
Challenge any oversimplified claim. Keep the explanation mathematically precise.`;

function safe(value) {
  return String(value ?? '').replace(/\\u0000/g, '').slice(0, 12000);
}

async function main() {
  const rawHost = process.env.OLLAMA_HOST || 'http://127.0.0.1:11434';
  const host = rawHost.endsWith('/') ? rawHost.slice(0, -1) : rawHost;
  const model = process.env.OLLAMA_MODEL || 'qwen2.5:0.5b';
  const report = {
    schema: 'zeref-guest-tutor-run/v2',
    created_at: new Date().toISOString(),
    provider: 'ollama-local',
    selection: 'configured-local-downloadable-model',
    catalog_count: 1,
    selected_model: model,
    catalog_http_status: null,
    request_http_status: null,
    response: null,
    error: null,
    assignment
  };
  try {
    const tags = await fetch(host + '/api/tags', {signal: AbortSignal.timeout(15000)});
    report.catalog_http_status = tags.status;
    if (!tags.ok) throw new Error('Local Ollama catalog returned HTTP ' + tags.status + '.');
    const payload = await tags.json();
    const available = Array.isArray(payload?.models) ? payload.models : [];
    if (!available.some(item => item?.name === model || item?.model === model)) {
      throw new Error('Configured local model is not downloaded: ' + model);
    }
    const response = await fetch(host + '/api/chat', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        model,
        stream: false,
        messages: [
          {role: 'system', content: 'You are a temporary independent mathematics tutor. You are not Zeref. Answer accurately and identify assumptions.'},
          {role: 'user', content: assignment}
        ],
        options: {temperature: 0.2, num_predict: 700}
      }),
      signal: AbortSignal.timeout(180000)
    });
    report.request_http_status = response.status;
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error('Local model request returned HTTP ' + response.status + ': ' + safe(body?.error || response.statusText));
    report.response = safe(body?.message?.content || body?.response || '');
    if (!report.response) throw new Error('The local model returned an empty response.');\n    report.quality = evaluateTutorResponse(report.response);\n    report.lesson_accepted = report.quality.accepted;
  } catch (error) {
    report.error = safe(error?.message || error);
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
    '- Result: ' + (report.response ? 'candidate response received' : 'no tutor response'),\n    '- Lesson quality: ' + (report.lesson_accepted ? 'ACCEPTED' : 'REJECTED'),\n    '- Missing checks: ' + (report.quality?.missing?.join(', ') || 'none'),\n    '- Rejected claims detected: ' + Boolean(report.quality?.rejectedClaims),
    '',
    report.response ? '### Guest model response\n\n' + report.response : '### Exact blocker\n\n' + (report.error || 'No response returned.'),
    '',
    '_Local downloadable model. This guest-tutor call does not alter Zeref weights, identity, checkpoints, or diary history._'
  ].join('\n');
  await writeFile('guest-tutor-report.md', md + '\n', {mode: 0o600});
  console.log(JSON.stringify({
    provider: report.provider,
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
