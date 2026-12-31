// Deploy only after reviewed fixture and isolated Azure proof. No credentials in the bundle.
import {handlePrivateBrain} from './zeref-private-brain-core.mjs';
import {primaryStorageConfig,getBlob,putBlob,deleteBlob} from '../../apps/beastbox-cloud/lib/cosmos/azure-blob.mjs';
export function makeAzureIO(env){
 const cfg=primaryStorageConfig(env);
 if(!cfg)return null;
 return {get:name=>getBlob(cfg,name),put:(name,text,opts)=>putBlob(cfg,name,text,opts),delete:(name,opts)=>deleteBlob(cfg,name,opts)};
}
export default {async fetch(request,env){
 // Operational deployment requires explicit enable and an issuance limiter.
 if(env.PRIVATE_BRAIN_ENABLED!=='true'||!env.PRIVATE_BRAIN_ISSUANCE_LIMITER)return new Response(null,{status:503,headers:{'Cache-Control':'no-store'}});
 let io;try{io=makeAzureIO(env);}catch{return new Response(null,{status:503,headers:{'Cache-Control':'no-store'}});}
 return handlePrivateBrain(request,{io,secret:env.BEASTBOX_CLOUD_AUTH_SECRET,scope:'private-pages-bridge/v1',
  allowIssue:async req=>{const ip=req.headers.get('CF-Connecting-IP');if(!ip)return false;const result=await env.PRIVATE_BRAIN_ISSUANCE_LIMITER.limit({key:ip});return result.success===true;}});
}};
