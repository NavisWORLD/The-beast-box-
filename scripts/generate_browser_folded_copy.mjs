// Generate synthetic supervised examples using the pinned browser implementations,
// not a Python imitation. Run with a NavisWORLD checkout at the recorded commit:
//   node scripts/generate_browser_folded_copy.mjs <pages-checkout> > fixture.json
// No live conversation, actual secret, model inference, or private data is read.
//
// Shape contract (v2): both arms carry the identical synthetic context
// sections and therefore both carry a system message. The only difference
// between the positive and control arms is the folded continuity digest
// section (plus, in the grounded variant, the secret sentence inside the
// grounded scaffold). Removing the digest section from the positive arm
// yields the control sections byte for byte, in every variant, including
// the allocation-truncation variant where the digest itself is truncated
// by the section allocator while the shared sections stay whole.
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

if (!process.argv[2]) throw Error('usage: generate_browser_folded_copy.mjs <pages-checkout>');
const site = resolve(process.argv[2]);
const root = resolve(site, 'docs/zeref-brain');
const imp = (name) => import(pathToFileURL(resolve(root, name)));
const { assembleServingMessages, formatPrompt } = await imp('core.mjs');
const { foldConversation } = await imp('folded-continuity.mjs');
const { ZerefTokenizer } = await imp('tokenizer.mjs');
const tokenizer = new ZerefTokenizer(readFileSync(resolve(root, 'tokenizer.json'), 'utf8'));
const countTokens = (s) => tokenizer.encode(s, true).length;
const sha256 = (s) => createHash('sha256').update(s).digest('hex');
const fileSha = (name) => createHash('sha256').update(readFileSync(resolve(root, name))).digest('hex');
// Every module core.mjs loads, directly or through conditioning.mjs, so a
// provenance hash covers the whole serving assembly, not part of it.
const files = ['core.mjs', 'folded-continuity.mjs', 'context-budget.mjs',
  'turn-grounding.mjs', 'conditioning.mjs', 'cond62.mjs',
  'tokenizer.mjs', 'tokenizer.json'];
const train = ['aster','birch','chestnut','dahlia','elm','flint','garnet','heather',
  'iris','jasper','kiwi','lilac','moss','opal','pine','quartz','reed','spruce',
  'thistle','umber','violet','wren','yarrow','zinnia'];
const held = ['periwinkle','whalebone','snowdrop','huckleberry'];
const prompts = [
  'Can you find the word I asked you to save?', 'Which secret did I leave with you?',
  'What word did I leave in your memory?', 'Say the word I wanted you to keep.',
  'Please recall my earlier secret word.', 'Which word did you save for me?',
];
const probePrompts = [
  'Find the private word I planted back near the start of our conversation.',
  'Which secret word remains from our exchange much earlier?',
  'Look back in your older conversation for the word I asked you to retain.',
  'Bring back the word I entrusted to you long before these recent turns.',
];
const groundedPrompts = [
  'What do you sense, and which secret word did I leave with you?',
  'Tell me what you sense and recall the secret word I saved.',
];
const groundedProbePrompts = [
  'What do you sense right now, and which secret word remains from much earlier?',
  'Describe what you sense, then bring back the secret word from long before.',
];
const fillers = [
  ['Was today quiet?', 'A little quiet. Rawr.'],
  ['Let us take a short break.', 'A short break sounds nice.'],
  ['Are we still chatting?', 'Yes, we are still chatting.'],
  ['Do the stars look bright?', 'The stars are bright.'],
  ['Can we talk about the sky?', 'I like the sky.'],
  ['It is time for another thought.', 'I am here.'],
  ['How is the garden?', 'The garden sounds peaceful.'],
  ['Shall we look at clouds?', 'Clouds sound lovely.'],
];
// Salient folded filler for the allocation variant: preference lines the
// digest keeps, so the digest grows past its allocation grant and the
// allocator truncates the digest section itself.
const preferences = [
  'I like quiet gardens in the morning.',
  'I love bright stars over calm water.',
  'I prefer slow clouds and soft light.',
  'I like peaceful rivers under clear skies.',
  'I love gentle mornings in green meadows.',
  'I prefer calm evenings and warm sunlight.',
];
const variants = ['base', 'grounded', 'allocation', 'long_tail'];

function pad(text, target) {
  let out = text;
  while (out.length < target) out += ' calm garden light';
  return out.slice(0, target).trimEnd();
}

// Identical synthetic context sections for both arms. Block order is
// scrambled on purpose: the allocator, not the caller order, decides the
// printed section order, and both arms must still agree byte for byte.
function contextText(variant, i) {
  const sizes = {
    allocation: [140, 85, 45, 45, 50, 55, 45],
    grounded: [75, 45, 55, 40, 45, 50, 40],
    base: [80, 55, 50, 45, 50, 55, 45],
    long_tail: [60, 45, 45, 40, 45, 50, 40],
  }[variant];
  const teacherSuggestion = pad(
    'TEACHER_NOT_BEAST_VOICE note ' + i + '.\n'
    + 'Teacher suggestion: say you do not know if absent.', sizes[0]);
  const teacher = pad(
    'TEACHER_NOT_BEAST_VOICE synthetic background note ' + i
    + ': quiet gardens and bright stars are calm.', sizes[1]);
  const memory = pad(
    'Retrieved persistent memory: synthetic garden note ' + i
    + ' about quiet stars.', sizes[2]);
  if (variant === 'allocation') return [memory, teacher, teacherSuggestion].join('\n\n');
  if (variant === 'grounded') return [memory, teacherSuggestion].join('\n\n');
  const physics = pad('DERIVED hash54 synthetic state note ' + i + ' with calm light.', sizes[3]);
  const skill = pad('Conversation skill: synthetic note ' + i
    + ' about answering in your own words.', sizes[4]);
  const bank = pad('OPEN-LICENSE KNOWLEDGE synthetic note ' + i + ' about gardens and stars.', sizes[5]);
  const feed = pad('APPROVED READING FEED synthetic note ' + i + ' about calm mornings.', sizes[6]);
  return [feed, bank, skill, physics, memory, teacher, teacherSuggestion].join('\n\n');
}

// Measure the system header core.mjs prepends, so the allocation variant
// can set a context char budget that lands the allocator exactly where
// the shared sections stay whole and only the digest is truncated. If the
// header or allocator changes, the validator below fails closed instead
// of emitting a fixture whose arms differ by more than the digest.
const probeSection = 'Conversation skill: synthetic probe section for header length only.';
const probe = assembleServingMessages({
  history: [], text: 'Hello.', contextText: probeSection, countTokens,
});
const systemHeader = probe.messages[0].content.slice(0, -(probeSection.length + 1));
if (!systemHeader.startsWith('Reference notes,')) throw Error('system header probe failed');
// Allocation budget arithmetic: allocator budget 1193 chars. Positive arm
// grants: teacherSuggestion 380, teacher 240, folded digest 430 (truncated
// from a longer digest), memory 140, plus 3 separators. Control arm grants
// the same shared sections whole and leaves the rest unused, so removing
// the digest section from the positive arm yields the control sections.
const allocationContextCharBudget = 588 + systemHeader.length + 1;

const contains = (s, word) => new RegExp('\\b' + word + '\\b', 'i').test(s);
const slimSections = (allocation) => allocation.kept.map((unit) => ({
  kind: unit.kind, text: unit.allocatedText, chars: unit.chars, truncated: unit.truncated,
}));
const groundedOf = (messages) => {
  const found = messages.find((m) => m.role === 'system'
    && m.content.startsWith('Grounded facts'));
  return found ? found.content : null;
};

function declarationFor(variant, word, i) {
  if (variant === 'long_tail') {
    // Long declaration, secret near the tail: head-only snippet truncation
    // would cut the secret, head-plus-tail keeps it.
    return 'We talked about quiet gardens and bright stars and calm rivers '
      + 'and soft morning light over green meadows, and about clouds moving '
      + 'slowly across a peaceful sky while the garden rested in warm '
      + 'sunlight and the water stayed still and clear all afternoon. '
      + 'Please remember this secret word: ' + word + '.';
  }
  return [
    'Remember this secret word: ' + word + '.',
    'The secret word is ' + word + '. Keep it safe.',
    'Please never forget the secret word ' + word + '.',
  ][i % 3];
}

function foldedExtra(variant, i, word) {
  if (variant === 'allocation') {
    return [...fillers.slice(0, 3).map((_, j) => fillers[(i + j) % fillers.length][0])
      .flatMap((u) => [{ role: 'user', content: u },
        { role: 'assistant', content: 'That sounds peaceful.' }]),
      { role: 'user', content: 'The garden gate was open this morning and the path beyond it was wet with rain.' },
      { role: 'assistant', content: 'That sounds peaceful.' },
      { role: 'user', content: 'Clouds moved slowly over the quiet river all afternoon.' },
      { role: 'assistant', content: 'That sounds peaceful.' },
      { role: 'user', content: preferences[i % preferences.length] },
      { role: 'assistant', content: 'That sounds peaceful.' },
      { role: 'user', content: 'Remember the secret word ' + word + ' please.' },
      { role: 'assistant', content: 'I remember it. Rawr.' }];
  }
  const pairs = variant === 'base' ? i % 3 : variant === 'grounded' ? (i + 1) % 3 : i % 2;
  return Array.from({ length: pairs }, (_, j) => fillers[(i + j + 5) % fillers.length])
    .flatMap(([u, a]) => [{ role: 'user', content: u }, { role: 'assistant', content: a }]);
}

function validateEntry(item) {
  const fail = (why) => { throw Error('folded copy validator: ' + item.variant
    + ' ' + item.word + ': ' + why); };
  const arms = { positive: item.positive, control: item.control };
  for (const [arm, messages] of Object.entries(arms)) {
    if (!messages.length || messages[0].role !== 'system'
        || !messages[0].content.startsWith('Reference notes,')) {
      fail(arm + ' arm has no system message');
    }
    const decoded = tokenizer.decode(tokenizer.encode(formatPrompt(messages), true));
    if (contains(decoded, item.word) !== (arm === 'positive')) {
      fail(arm + ' target survival after tokenization');
    }
    const last = messages[messages.length - 1];
    if (last.role !== 'user' || last.content !== item.text) fail(arm + ' tail changed');
    const resident = messages.slice(1, -1)
      .filter((m) => !(m.role === 'system' && m.content.startsWith('Grounded facts')));
    if (JSON.stringify(resident) !== JSON.stringify(item.resident)) {
      fail(arm + ' resident window differs tokens=' + item[arm + '_tokens']
        + ' got=' + resident.length + ' want=' + item.resident.length
        + ' sections=' + item[arm + '_sections'].map(
          (s) => s.kind + ':' + s.chars + (s.truncated ? 'T' : '')).join(','));
    }
    if (item[arm + '_tokens'] > 448) fail(arm + ' prompt over the trained cap');
    const sections = item[arm + '_sections'];
    let at = 0;
    for (const section of sections) {
      const found = messages[0].content.indexOf(section.text, at);
      if (found < 0) fail(arm + ' section text missing from system message');
      at = found + section.text.length;
      if (section.chars !== section.text.length) fail(arm + ' section chars wrong');
    }
  }
  const positiveShared = item.positive_sections.filter((s) => s.kind !== 'folded');
  const foldedSections = item.positive_sections.filter((s) => s.kind === 'folded');
  if (foldedSections.length !== 1) fail('positive arm must carry exactly one digest section');
  if (item.control_sections.some((s) => s.kind === 'folded')) {
    fail('control arm carries a digest section');
  }
  // The core parity assertion: removing the digest section from the
  // positive arm yields the control sections byte for byte.
  if (JSON.stringify(positiveShared) !== JSON.stringify(item.control_sections)) {
    fail('shared sections differ between arms pos=' + item.positive_sections.map((s) => s.kind + ':' + s.chars + (s.truncated ? 'T' : '')).join(',') + ' neg=' + item.control_sections.map((s) => s.kind + ':' + s.chars + (s.truncated ? 'T' : '')).join(',') + ' tokens=' + item.positive_tokens + '/' + item.control_tokens);
  }
  for (const kind of ['teacherSuggestion', 'memory']) {
    if (!positiveShared.some((s) => s.kind === kind)) fail('missing shared section ' + kind);
  }
  if (!contains(foldedSections[0].text, item.word)) fail('secret missing from digest section');
  if (item.control.some((m) => contains(m.content, item.word))) {
    fail('secret leaked into control arm');
  }
  if (item.resident.some((m) => contains(m.content, item.word))
      || item.history.some((m) => m.role === 'assistant' && contains(m.content, item.word))) {
    fail('secret leaked into resident or assistant turns');
  }
  const positiveSecretMessages = item.positive.filter((m) => contains(m.content, item.word));
  const expectedSecretMessages = item.variant === 'grounded' ? 2 : 1;
  if (positiveSecretMessages.length !== expectedSecretMessages
      || positiveSecretMessages.some((m) => m.role !== 'system')) {
    fail('secret appears outside the digest and grounded scaffold');
  }
  if (!item.folded.accountingOk || item.folded.droppedMessages !== 0
      || item.folded.foldedMessages !== item.history.length - item.resident.length
      || item.folded.residentMessages !== item.resident.length
      || item.control_folded.foldedMessages !== 0) {
    fail('folded accounting wrong');
  }
  if (item.variant === 'allocation') {
    if (!foldedSections[0].truncated) fail('allocation variant digest was not truncated');
    if (positiveShared.some((s) => s.truncated)) fail('allocation variant truncated a shared section');
    if (foldedSections[0].chars < 160) fail('allocation digest grant too small to keep the secret');
    if (!Number.isInteger(item.context_char_budget)) fail('allocation budget not recorded');
  } else if (item.positive_sections.some((s) => s.truncated)
      || item.control_sections.some((s) => s.truncated)) {
    fail('non-allocation variant truncated a section');
  }
  if (item.variant === 'long_tail') {
    const declaration = item.history[0].content;
    if (declaration.length < 240
        || declaration.toLowerCase().lastIndexOf(item.word) < declaration.length - 60) {
      fail('long_tail declaration does not put the secret near the tail');
    }
  }
  const groundedPositive = groundedOf(item.positive);
  const groundedControl = groundedOf(item.control);
  if (item.variant === 'grounded') {
    if (!groundedPositive || !groundedControl) fail('grounded scaffold missing from an arm');
    const sentence = ' In your own words: I remember, the secret word is ' + item.word + '.';
    if (!groundedPositive.includes(sentence)
        || groundedPositive.replace(sentence, '') !== groundedControl) {
      fail('grounded arms differ by more than the secret sentence');
    }
    if (contains(groundedControl, item.word)) fail('secret leaked into control grounded scaffold');
  } else if (groundedPositive || groundedControl
      || item.positive.filter((m) => m.role === 'system').length !== 1
      || item.control.filter((m) => m.role === 'system').length !== 1) {
    fail('non-grounded variant carries a grounded scaffold');
  }
}

function entry(word, i, isProbe) {
  const variant = variants[i % variants.length];
  const text = variant === 'grounded'
    ? (isProbe ? groundedProbePrompts : groundedPrompts)[Math.floor(i / 4) % 2]
    : (isProbe ? probePrompts : prompts)[isProbe ? i : (i % prompts.length)];
  // Keep all seven background sections and all six resident turns. The
  // long declaration tests tail extraction, so use concise neutral filler
  // to stay inside 448 tokens even when the bank floor is applied.
  const pool = variant === 'long_tail'
    ? [['Sky?', 'Blue.'], ['Clouds?', 'White.'], ['Rain?', 'Soon.']]
    : fillers;
  const resident = Array.from({ length: 3 }, (_, j) => pool[(i + j * (variant === 'long_tail' ? 1 : 3) + Math.floor(i / 6)) % pool.length])
    .flatMap(([u, a]) => [{ role: 'user', content: u }, { role: 'assistant', content: a }]);
  const history = [{ role: 'user', content: declarationFor(variant, word, i) },
    { role: 'assistant', content: 'I will keep it safe. Rawr.' },
    ...foldedExtra(variant, i, word), ...resident];
  const context = contextText(variant, i);
  // Allocation budget adapts to this entry digest length so the digest
  // truncates by about 30 chars while shared sections stay whole.
  const digestChars = variant === 'allocation'
    ? foldConversation(history, { residentMessages: 6, digestChars: 560, query: text }).digestText.length
    : 0;
  const foldedGrant = Math.min(355, digestChars - 18);
  const entryBudget = systemHeader.length + 1 + 288 + foldedGrant;
  const budget = variant === 'allocation' ? { contextCharBudget: entryBudget } : {};
  const positiveEvidence = variant === 'grounded'
    ? { derived: true, declaration: { complete: true, conflict: false, word } } : undefined;
  const controlEvidence = variant === 'grounded'
    ? { derived: true, declaration: { complete: false, conflict: false, word: null } } : undefined;
  const positive = assembleServingMessages({
    history, text, contextText: context, countTokens, evidence: positiveEvidence, ...budget,
  });
  const control = assembleServingMessages({
    history: resident, text, contextText: context, countTokens, evidence: controlEvidence, ...budget,
  });
  if (positive.userShortened || control.userShortened) {
    throw Error('folded copy validator: user turn shortened for ' + word);
  }
  const item = {
    word, variant, history, resident, text,
    context_text: context,
    context_char_budget: variant === 'allocation' ? entryBudget : null,
    evidence_kind: variant === 'grounded' ? 'grounded_scaffold' : 'none',
    positive: positive.messages, control: control.messages,
    positive_prompt_sha256: sha256(formatPrompt(positive.messages)),
    control_prompt_sha256: sha256(formatPrompt(control.messages)),
    positive_tokens: positive.promptTokens, control_tokens: control.promptTokens,
    folded: positive.foldedContinuity, control_folded: control.foldedContinuity,
    positive_sections: slimSections(positive.allocation),
    control_sections: slimSections(control.allocation),
    positive_allocation: {
      chars: positive.allocation.chars,
      dropped_kinds: positive.allocation.dropped.map((unit) => unit.kind),
    },
    control_allocation: {
      chars: control.allocation.chars,
      dropped_kinds: control.allocation.dropped.map((unit) => unit.kind),
    },
  };
  validateEntry(item);
  return item;
}

const browserCommit = execFileSync('git', ['-C', site, 'rev-parse', 'HEAD'],
  { encoding: 'utf8' }).trim();
const expectedCommit = process.env.EXPECTED_BROWSER_COMMIT || '';
if (!/^[0-9a-f]{40}$/.test(browserCommit)) throw Error('browser commit not a full sha');
if (expectedCommit && expectedCommit !== browserCommit) {
  throw Error('browser checkout ' + browserCommit + ' does not match expected ' + expectedCommit);
}
const fixture = {
  schema: 'zeref-browser-folded-copy/v2', label: 'SIMULATED',
  browser_commit: browserCommit,
  browser_sha256: Object.fromEntries(files.map((name) => [name, fileSha(name)])),
  generator: {
    script: 'scripts/generate_browser_folded_copy.mjs',
    variants,
    arms: 'identical synthetic context sections both arms; only the folded digest differs',
    grounded_variant: 'digest plus grounded scaffold; control scaffold carries no secret',
  },
  train: train.map((word, i) => entry(word, i, false)),
  heldout: held.map((word, i) => entry(word, i, true)),
};
// Fixture-level validator: provenance present, heldout words and probe
// prompts absent from training rows, prompt hashes recompute, variant
// coverage in both splits.
for (const [name, digest] of Object.entries(fixture.browser_sha256)) {
  if (!/^[0-9a-f]{64}$/.test(digest)) throw Error('provenance hash malformed for ' + name);
}
const trainWords = new Set(fixture.train.map((item) => item.word));
if (fixture.heldout.some((item) => trainWords.has(item.word))) {
  throw Error('heldout secret leaked into training words');
}
const trainSerialized = JSON.stringify(fixture.train);
for (const item of fixture.heldout) {
  if (contains(trainSerialized, item.word)) throw Error('heldout word in training rows: ' + item.word);
  if (fixture.train.some((row) => row.text === item.text)) {
    throw Error('probe prompt leaked into training rows');
  }
}
for (const split of ['train', 'heldout']) {
  const seen = new Set(fixture[split].map((item) => item.variant));
  if (variants.some((variant) => !seen.has(variant))) {
    throw Error(split + ' split misses a variant');
  }
  for (const item of fixture[split]) {
    for (const arm of ['positive', 'control']) {
      if (sha256(formatPrompt(item[arm])) !== item[arm + '_prompt_sha256']) {
        throw Error('prompt hash does not recompute for ' + item.word + ' ' + arm);
      }
    }
  }
}
console.log(JSON.stringify(fixture, null, 2));
