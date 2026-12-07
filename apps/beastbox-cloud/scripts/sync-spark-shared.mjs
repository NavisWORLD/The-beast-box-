// Publish the existing browser-only care rules for the existing static Spark page.
// These are byte-for-byte copies, never a second implementation.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
for(const name of ['session','learn','adventure','beast-audio','beast-audio-engine','behavior','recorded-qvm-stimulus','qpack/canon','qpack/sha','brain','beast-talk','native-optics','chat-viewport','visitor-growth','private-chat','emotion','teacher-distill','unified-physics']){
 const src=new URL(`../lib/companion/${name}.mjs`,import.meta.url);
 const dest=new URL(`../public/spark/shared/${name}.mjs`,import.meta.url);
 mkdirSync(new URL('.',dest),{recursive:true});
 const text=readFileSync(src,'utf8');
 writeFileSync(dest,name==='beast-talk'?text.replace('../../public/spark/engine.mjs','../engine.mjs'):text);
}
// beast-talk imports the deterministic length/extraction helpers from ../library/ (see lib/library/).
for(const name of ['text','limits']){
 const src=new URL(`../lib/library/${name}.mjs`,import.meta.url);
 const dest=new URL(`../public/spark/library/${name}.mjs`,import.meta.url);
 mkdirSync(new URL('.',dest),{recursive:true});
 writeFileSync(dest,readFileSync(src,'utf8'));
}

// beast-talk imports the lived-exchange receipt helpers from ../zeref/ (see lib/zeref/).
// Without this copy the browser module graph 404s on /spark/zeref/lived-exchange.mjs,
// app.mjs never runs, and the Spark page hangs at boot (006 capture stall, 2026-11-08).
{
 const src=new URL('../lib/zeref/lived-exchange.mjs',import.meta.url);
 const dest=new URL('../public/spark/zeref/lived-exchange.mjs',import.meta.url);
 mkdirSync(new URL('.',dest),{recursive:true});
 writeFileSync(dest,readFileSync(src,'utf8'));
}

// Beach Two's toy.js loads these as raw public files. Byte copies, not a second sun.
for (const name of ['one-sun.mjs', 'light-rig.mjs']) {
 const src=new URL(`../lib/universe/${name}`,import.meta.url);
 const dest=new URL(`../public/universe/${name}`,import.meta.url);
 writeFileSync(dest,readFileSync(src,'utf8'));
}
