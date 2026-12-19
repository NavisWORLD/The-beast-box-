import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { modeFor } from '../lib/companion/gba-dock.mjs';

const talkSource = await readFile(new URL('../components/beast-cage-talk.tsx', import.meta.url), 'utf8');

test('Talk to Zeref exposes the existing Pocket World and GBA rooms', () => {
  assert.match(talkSource, /data-pocket-dimension-hub/);
  assert.match(talkSource, /href="\/beast-cage\/world" data-pocket-dimension-link/);
  assert.match(talkSource, /href="\/beast-cage\/go" data-gba-room-link/);
});

test('the GBA dock stays available in Talk and expands on the game route', () => {
  assert.equal(modeFor('/beast-cage/talk'), 'mini');
  assert.equal(modeFor('/beast-cage/go'), 'full');
});

test('the Talk room explains that game saves and Zeref records are separate', () => {
  assert.match(talkSource, /Game saves stay with the cartridge/);
  assert.match(talkSource, /Zeref's identity, conversation and learning records remain separate/);
});
