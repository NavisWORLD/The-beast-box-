#!/usr/bin/env node
// Persist each successful Talk to Zeref interaction as an immutable identity experience.
// This records experience, not verified knowledge and not a training update.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
function canonicalJson(value){
  if(value===null)return 'null';
  if(typeof value==='boolean')return value?'true':'false';
  if(typeof value==='string')return JSON.stringify(value);
  if(typeof value==='number'){if(!Number.isFinite(value))throw new Error('Invalid number');return JSON.stringify(value);}
  if(Array.isArray(value))return '['+value.map(canonicalJson).join(',')+']';
  const keys=Object.keys(value).sort();
  return '{'+keys.map(key=>JSON.stringify(key)+':'+canonicalJson(value[key])).join(',')+'}';
}

export const IDENTITY_ID='bb-deada969';
export const EVENT_SCHEMA='zeref-identity-experience/v1';
const sha256=value=>createHash('sha256').update(value).digest('hex');
const text=value=>String(value??'');

export function buildTalkMemoryEvent(reply,env=process.env){
  if(!reply||typeof reply!=='object')throw new TypeError('Talk reply must be an object.');
  if(reply.edited!==false)throw new Error('Only verbatim, unedited Zeref replies can enter the identity ledger.');
  if(!reply.checkpoint_sha256||!/^([a-f0-9]{64})$/i.test(reply.checkpoint_sha256))throw new Error('Missing verified checkpoint SHA-256.');
  const eventId=text(env.ZEREF_TALK_EVENT_ID).trim();
  if(!/^[A-Za-z0-9._-]{1,100}$/.test(eventId))throw new Error('Missing or invalid stable Talk event id.');
  const userText=text(reply.cory);
  const assistantText=text(reply.zeref);
  if(!userText.trim())throw new Error('Talk event has no user message.');
  if(reply.empty||!assistantText.trim())throw new Error('Empty model output is not stored as a completed interaction.');
  const source=text(env.ZEREF_TALK_SOURCE||'unknown');
  const conversationId=env.ZEREF_TALK_ISSUE?'github-issue-'+text(env.ZEREF_TALK_ISSUE):'github-run-'+eventId;
  const base={
    schema:EVENT_SCHEMA,event_id:eventId,identity_id:IDENTITY_ID,
    event_type:'conversation_experience',classification:'experience_unverified',
    source,conversation_id:conversationId,
    comment_id:env.ZEREF_TALK_COMMENT_ID?text(env.ZEREF_TALK_COMMENT_ID):null,
    created_at:text(env.ZEREF_TALK_CREATED_AT||new Date().toISOString()),user_text:userText,assistant_text:assistantText,
    user_text_sha256:sha256(userText),assistant_text_sha256:sha256(assistantText),
    model:{checkpoint_step:Number(reply.step),checkpoint_sha256:reply.checkpoint_sha256,release_tag:text(reply.release_tag)},
    learning_effect:'none_claimed',training_eligible:false,
    note:'Conversation evidence only. This record does not assert factual correctness, retention, or model learning.'
  };
  return {...base,event_sha256:sha256(canonicalJson(base))};
}

export async function writeImmutableExperience(cfg,event,io=null){
  const store=io??await import('../lib/cosmos/azure-blob.mjs');
  const name='beasts/'+IDENTITY_ID+'/experiences/talk/'+event.event_id+'.json';
  await store.ensureContainer(cfg);
  const body=canonicalJson(event);
  const prior=await store.getBlob(cfg,name);
  if(prior){
    const saved=JSON.parse(prior.text);
    if(saved.event_sha256!==event.event_sha256)throw new Error('Talk event id already exists with different content; refusing overwrite.');
    return {status:'already_recorded',name,event_sha256:saved.event_sha256};
  }
  try{
    await store.putBlob(cfg,name,body,{ifNoneMatch:'*'});
    return {status:'recorded',name,event_sha256:event.event_sha256};
  }catch(error){
    const raced=await store.getBlob(cfg,name).catch(()=>null);
    if(raced){
      const saved=JSON.parse(raced.text);
      if(saved.event_sha256===event.event_sha256)return {status:'already_recorded',name,event_sha256:saved.event_sha256};
    }
    throw error;
  }
}

async function main(){
  const path=process.argv[2];
  if(!path)throw new Error('Usage: zeref-talk-memory-gate.mjs reply.json');
  const reply=JSON.parse(readFileSync(path,'utf8'));
  const event=buildTalkMemoryEvent(reply);
  const {primaryStorageConfig,storagePeerConfig}=await import('../lib/cosmos/azure-blob.mjs');
  const peers=[['azurequantumb0ab',primaryStorageConfig()],['beastcosmos',storagePeerConfig('beastcosmos')]];
  const results=[];
  for(const [peer,cfg] of peers){
    if(!cfg)throw new Error('Identity memory peer is not configured: '+peer);
    results.push({peer,...await writeImmutableExperience(cfg,event)});
  }
  console.log('ZEREF_IDENTITY_MEMORY='+JSON.stringify({identity_id:IDENTITY_ID,event_id:event.event_id,event_sha256:event.event_sha256,results}));
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  main().catch(error=>{console.error('ZEREF_IDENTITY_MEMORY_FAILED='+String(error?.message||error));process.exitCode=1;});
}
