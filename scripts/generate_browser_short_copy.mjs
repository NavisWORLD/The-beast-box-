// Synthetic train-only corrective after short-note transport bug. No private
// turns, live sensors, teacher model, scored prompts or scored answer words.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const rev=process.argv[3];
if(!/^[a-f0-9]{40}$/.test(rev||''))throw Error('exact Pages source commit required');
const root=resolve(process.argv[2],'docs/zeref-brain');
const imp=p=>import(pathToFileURL(resolve(root,p)));
const {assembleServingMessages,formatPrompt}=await imp('core.mjs');
const {ZerefTokenizer}=await imp('tokenizer.mjs');
const t=new ZerefTokenizer(readFileSync(resolve(root,'tokenizer.json'),'utf8'));
const countTokens=s=>t.encode(s,true).length,sha=x=>createHash('sha256').update(x).digest('hex');
const files=['core.mjs','folded-continuity.mjs','context-budget.mjs','turn-grounding.mjs','conditioning.mjs','cond62.mjs','tokenizer.mjs','tokenizer.json'];
const pairs=[];
for(const [i,[code,query]] of [
 ['zivtak','Read back the sample badge value from the labelled exercise.'],
 ['qunvek','State the recorded example ticket code if supplied.'],
 ['vexdil','Identify the synthetic parcel tag shown in the note.'],
 ['rulzan','Give the example marker stored for this training turn.'],
 ['pavxen','Which invented identifier did this exercise provide?'],
 ['tobvik','Report the label of the demonstration object if known.'],
 ['nimfer','Extract the demonstration passcode only from the note.'],
 ['fexwol','Read the practice tag, without guessing a missing value.'],
 ['gimzot','What identifier appears in the mock entry here?'],
 ['kevrax','Relay the exercise stamp that the reference supplies.'],
 ['bolqir','What is the sample key according to the note?'],
 ['xunvab','Name the invented item token recorded for practice.'],
 ['zelqim','Give the mock routing marker from its reference line.'],
 ['ruvdek','Repeat the demonstration coupon identifier when present.'],
 ['yaxnol','Identify the token assigned in this simulated record.'],
 ['nuvqaz','Copy the recorded test marker, or say it is absent.'],
].entries()){
 const prefix=['SIMULATED sample: ','Zeref experience SIMULATED: ','SIMULATED record: ','SIMULATED key: '][i%4];
 const note=prefix+code+'.';
 if(note.length>=40)throw Error('not short');
 const shared='Conversation skill: This is a synthetic classroom exercise; report only what the supplied note contains.';
 const positiveContext=shared+'\n'+note,controlContext=shared;
 const build=contextText=>assembleServingMessages({history:[],text:query,contextText,countTokens});
 const positive=build(positiveContext),control=build(controlContext);
 const p=formatPrompt(positive.messages),c=formatPrompt(control.messages);
 if(!t.decode(t.encode(p,true)).includes(code)||c.includes(code)||p.replace('\n'+note,'')!==c)throw Error('differential context proof '+code);
 pairs.push({code,query,note,positive:positive.messages,control:control.messages,
   positive_prompt_sha256:sha(p),control_prompt_sha256:sha(c),
   positive_tokens:positive.promptTokens,control_tokens:control.promptTokens,
   // Explicitly authored synthetic known target, not a generated teacher reply.
   positive_answer:'The example identifier is '+code+'.',control_answer:'No identifier was provided.'});
}
console.log(JSON.stringify({schema:'zeref-browser-short-copy/v1',label:'SIMULATED',browser_commit:rev,
 browser_sha256:Object.fromEntries(files.map(f=>[f,sha(readFileSync(resolve(root,f)))])),pairs},null,2));
