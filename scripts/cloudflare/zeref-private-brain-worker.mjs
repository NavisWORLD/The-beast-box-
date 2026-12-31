// Deploy only after reviewed fixture and isolated Azure proof. No credentials in the bundle.
import {handlePrivateBrain,ORIGIN} from './zeref-private-brain-core.mjs';
import {createHash} from 'node:crypto';
import {primaryStorageConfig,getBlob,putBlob,deleteBlob} from '../../apps/beastbox-cloud/lib/cosmos/azure-blob.mjs';
export function makeAzureIO(env){
 const cfg=primaryStorageConfig(env);
 if(!cfg)return null;
 return {get:name=>getBlob(cfg,name),put:(name,text,opts)=>putBlob(cfg,name,text,opts),delete:(name,opts)=>deleteBlob(cfg,name,opts)};
}
export default {async fetch(request,env){
 // Operational deployment requires explicit enable and an issuance limiter.
 const origin=request.headers.get('origin'), reply=(status)=>new Response(null,{status,headers:{'Cache-Control':'no-store',...origin===ORIGIN?{'Access-Control-Allow-Origin':ORIGIN,'Vary':'Origin'}:{}}});
 if(origin!==ORIGIN)return reply(403);
 if(env.PRIVATE_BRAIN_ENABLED!=='true'||!env.PRIVATE_BRAIN_ISSUANCE_LIMITER||!env.PRIVATE_BRAIN_REQUEST_LIMITER)return reply(503);
 if(request.method!=='OPTIONS'){
  const ip=request.headers.get('CF-Connecting-IP');
  if(!ip)return reply(429);
  try{
   if(!(await env.PRIVATE_BRAIN_REQUEST_LIMITER.limit({key:'ip:'+ip})).success)return reply(429);
   const auth=request.headers.get('authorization');
   if(auth&&!(await env.PRIVATE_BRAIN_REQUEST_LIMITER.limit({key:'owner:'+createHash('sha256').update(auth).digest('hex')})).success)return reply(429);
  }catch{return reply(503);}
 }
 let io;try{io=makeAzureIO(env);}catch{return new Response(null,{status:503,headers:{'Cache-Control':'no-store'}});}
 return handlePrivateBrain(request,{io,secret:env.BEASTBOX_CLOUD_AUTH_SECRET,scope:'private-pages-bridge/v1',
  allowIssue:async req=>{const ip=req.headers.get('CF-Connecting-IP');if(!ip)return false;const result=await env.PRIVATE_BRAIN_ISSUANCE_LIMITER.limit({key:ip});return result.success===true;}});
}};
