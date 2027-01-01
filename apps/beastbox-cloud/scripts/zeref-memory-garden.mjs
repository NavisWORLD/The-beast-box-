#!/usr/bin/env node
// Regenerate seven Markdown files from the existing verified public diary.
// No model requests, network calls, or diary writes. Manifest is committed last.
import {existsSync,readFileSync,readdirSync,mkdirSync,writeFileSync,renameSync} from 'node:fs';
import {resolve,join,dirname} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {publicGardenVault} from '../lib/zeref/memory-garden.mjs';
const ROOT=resolve(dirname(fileURLToPath(import.meta.url)),'../../..');
export function refreshPublicGarden(dir,{root=ROOT}={}){
 const state=JSON.parse(readFileSync(join(dir,'state.json'),'utf8'));
 const entries=readFileSync(join(dir,'diary.jsonl'),'utf8').split('\n').filter(Boolean).map(JSON.parse);
 const pin=JSON.parse(readFileSync(join(root,'apps/beastbox-cloud/lib/rawrphos-public-pin.json'),'utf8'));
 const readerDir=join(root,'evidence/zeref-read-001'),reading=[];
 if(existsSync(readerDir))for(const name of readdirSync(readerDir).filter(n=>/^\d{4}-\d{2}-\d{2}-chooses\.jsonl$/.test(n)).sort().slice(-7)){
  for(const line of readFileSync(join(readerDir,name),'utf8').split('\n').filter(Boolean)){
   try{const r=JSON.parse(line);reading.push({kind:r.kind,sha256:r.sha256,chosen_by:r.chosen_by});}catch{/* malformed row omitted */}
  }
 }
 const vault=publicGardenVault({state,entries,pin,reading}),out=join(dir,'memory-garden');mkdirSync(out,{recursive:true});
 for(const [name,body] of [...Object.entries(vault.files),['manifest.json',JSON.stringify(vault.manifest,null,2)+'\n']]){
  const dest=join(out,name),tmp=dest+'.tmp';writeFileSync(tmp,body);renameSync(tmp,dest);
 }
 return vault.manifest;
}
if(process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url){
 if(!process.argv[2])throw Error('usage: zeref-memory-garden.mjs <public-diary-dir>');
 console.log('CST_MEMORY_GARDEN '+JSON.stringify(refreshPublicGarden(process.argv[2])));
}
