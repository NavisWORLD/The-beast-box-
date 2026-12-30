// Use the actual pinned Pages tokenizer, verified by immutable file digests.
import fs from 'node:fs';import {createHash} from 'node:crypto';import {pathToFileURL} from 'node:url';import path from 'node:path';
const [mode,tokenizerFile,tokenizerJS,reference,input,output]=process.argv.slice(2);
const sha=b=>createHash('sha256').update(b).digest('hex');
const bytes=fs.readFileSync(tokenizerFile);
if(sha(bytes)!=='f704e9b75e816cc4ef203bc6c4afeeb966cbc11f369fb3b5f4d81c1505c8619c'||sha(fs.readFileSync(tokenizerJS))!=='6887e94b7eeb5a5e6208da1f9f663acfa6db30833c7300099dc5f8ebc6df1701')throw Error('tokenizer sha mismatch');
const {ZerefTokenizer}=await import(pathToFileURL(path.resolve(tokenizerJS)).href);const t=new ZerefTokenizer(bytes.toString());
const ref=JSON.parse(fs.readFileSync(reference));
if(ref.checkpoint_sha256!=='78b074e5281512264f0e82ae85925f7dd7ee0b17a8e8d265b46126d190fee554'||ref.greedy.length!==9)throw Error('reference checkpoint mismatch');
for(const g of ref.greedy){let p=g.messages.map(x=>x.role+': '+x.content).join('\n')+'\nassistant:';if(JSON.stringify(t.encode(p,true))!==JSON.stringify(g.prompt_ids))throw Error('reference encoding mismatch');}
const rows=JSON.parse(fs.readFileSync(input));
if(rows.length!==96)throw Error('invalid probe count');
let result;
if(mode==='prepare')result=rows.map(r=>({...r,prompt_ids:t.encode('user: '+r.user+'\nassistant:',true),expected_ids:t.encode(' '+r.expected),foil_ids:t.encode(' '+r.foil)}));
else if(mode==='decode')result=rows.map(r=>({...r,reply:t.decode(r.token_ids)}));
else throw Error('unknown mode');
fs.writeFileSync(output,JSON.stringify(result,null,2)+'\n');
