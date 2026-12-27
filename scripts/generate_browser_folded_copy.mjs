// Generate synthetic supervised examples using the pinned browser implementations,
// not a Python imitation. Run with a NavisWORLD checkout at the recorded commit.
// No live conversation, actual secret, model inference, or private data is read.
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const site = resolve(process.argv[2]);
const root = resolve(site, 'docs/zeref-brain');
const imp = (name) => import(pathToFileURL(resolve(root, name)));
const { assembleServingMessages, formatPrompt } = await imp('core.mjs');
const { foldConversation } = await imp('folded-continuity.mjs');
const { ZerefTokenizer } = await imp('tokenizer.mjs');
const tokenizer = new ZerefTokenizer(readFileSync(resolve(root, 'tokenizer.json'), 'utf8'));
const countTokens = (s) => tokenizer.encode(s, true).length;
const sha = (name) => createHash('sha256').update(readFileSync(resolve(root, name))).digest('hex');
const files = ['core.mjs', 'folded-continuity.mjs', 'context-budget.mjs', 'tokenizer.mjs', 'tokenizer.json'];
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
function entry(word, i, probe) {
  const text = (probe ? probePrompts : prompts)[probe ? i : (i % prompts.length)];
  const resident = Array.from({length: 3}, (_, j) => fillers[(i+j*3+Math.floor(i/6)) % fillers.length])
    .flatMap(([u,a]) => [{role:'user', content:u},{role:'assistant',content:a}]);
  const declaration = [
    'Remember this secret word: ' + word + '.',
    'The secret word is ' + word + '. Keep it safe.',
    'Please never forget the secret word ' + word + '.',
  ][i % 3];
  const history = [{role:'user',content:declaration},
    {role:'assistant',content:'I will keep it safe. Rawr.'}, ...resident];
  const folded = foldConversation(history, {residentMessages:6,digestChars:560,query:text});
  const positive = assembleServingMessages({history,text,countTokens});
  const control = assembleServingMessages({history:resident,text,countTokens});
  const contains = (s) => new RegExp('\\b'+word+'\\b','i').test(s);
  if (folded.resident.some(m=>contains(m.content)) || !contains(folded.digestText) ||
      positive.messages.filter(m=>contains(m.content)).length !== 1 ||
      positive.messages.find(m=>contains(m.content)).role !== 'system' ||
      control.messages.some(m=>contains(m.content)) ||
      positive.userShortened || control.userShortened) throw Error('fold isolation failed');
  return {word,history,resident,text,positive:positive.messages,control:control.messages,
    positive_prompt_sha256:createHash('sha256').update(formatPrompt(positive.messages)).digest('hex'),
    control_prompt_sha256:createHash('sha256').update(formatPrompt(control.messages)).digest('hex'),
    positive_tokens:positive.promptTokens,control_tokens:control.promptTokens,
    folded:positive.foldedContinuity, control_folded:control.foldedContinuity};
}
const fixture = {
  schema:'zeref-browser-folded-copy/v1', label:'SIMULATED',
  browser_commit: execFileSync('git',['-C',site,'rev-parse','HEAD'],{encoding:'utf8'}).trim(),
  browser_sha256:Object.fromEntries(files.map(name=>[name,sha(name)])),
  train:train.map((word,i)=>entry(word,i,false)),
  heldout:held.map((word,i)=>entry(word,i,true)),
};
console.log(JSON.stringify(fixture));
