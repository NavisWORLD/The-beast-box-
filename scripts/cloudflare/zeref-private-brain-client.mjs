// Proposed Pages client: not mounted or routed until the private Worker passes isolated proof.
const TOKEN='zeref.privateBrainCapability.v1';
const CONSENT='zeref.privateBrainConsent.v1';
const PATTERN=/^zpb1\.[0-9a-f]{64}$/;
export function privateBrainClient({endpoint,storage,fetcher=fetch}){
 const parsed=new URL(endpoint);
 // Deployment supplies this constant after proof, never a user-entered destination.
 if(parsed.protocol!=='https:'||parsed.username||parsed.password||parsed.pathname!=='/'||parsed.search||parsed.hash||!/^zeref-private-brain\.[a-z0-9-]+\.workers\.dev$/.test(parsed.hostname))throw Error('UNTRUSTED_PRIVATE_BRAIN_ENDPOINT');
 function token(){const t=storage.getItem(TOKEN);return PATTERN.test(t||'')?t:null;}
 function consented(){return storage.getItem(CONSENT)==='1';}
 async function call(method,path,body,credential=token()){
  const headers={};if(credential)headers.Authorization='Bearer '+credential;if(body!==undefined)headers['Content-Type']='application/json';
  let r;try{r=await fetcher(parsed.origin+path,{method,headers,body:body===undefined?undefined:JSON.stringify(body),credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'});}catch{throw Error('PRIVATE_BRIDGE_UNAVAILABLE');}
  let x;try{x=await r.json();}catch{throw Error('PRIVATE_BRIDGE_UNAVAILABLE');}
  if(!r.ok||!x.ok)throw Error(typeof x.status==='string'&&/^[A-Z_]+$/.test(x.status)?x.status:'PRIVATE_BRIDGE_UNAVAILABLE');return x;
 }
 return {
  consented,hasPrivateIdentity:()=>!!token(),
  async enable(explicitConsent){if(explicitConsent!==true)throw Error('EXPLICIT_CLOUD_CONSENT_REQUIRED');
   let x;if(token())x=await call('GET','/v1/session');else{
    x=await call('POST','/v1/session',{consent:true,schema:'zeref-pages-private-consent/v1'},null);
    if(!PATTERN.test(x.token||''))throw Error('INVALID_PRIVATE_CAPABILITY');
    storage.setItem(TOKEN,x.token);
   }
   storage.setItem(CONSENT,'1');return {active:true,revision:x.revision,head:x.head,eventCount:x.eventCount};
  },
  pause(){storage.removeItem(CONSENT);},
  async sync(verifiedBundle){if(!consented()||!token())throw Error('EXPLICIT_CLOUD_CONSENT_REQUIRED');
   const status=await call('GET','/v1/session');if(!consented())throw Error('CLOUD_PAUSED');
   return call('PUT','/v1/ledger',{revision:status.revision,bundle:verifiedBundle});
  },
  async restore(){if(!consented()||!token())throw Error('EXPLICIT_CLOUD_CONSENT_REQUIRED');
   const data=await call('GET','/v1/ledger');if(!consented())throw Error('CLOUD_PAUSED');return data.bundle;
  },
  async revoke(explicitErasure){if(explicitErasure!==true||!token())throw Error('EXPLICIT_ERASURE_REQUIRED');
   storage.removeItem(CONSENT);const r=await call('DELETE','/v1/session',{confirm:true});
   if(r.revoked!==true||r.activeRecordAbsent!==true)throw Error('ERASURE_PENDING');
   storage.removeItem(TOKEN);return {revoked:true,activeRecordAbsent:true};
  }
 };
}
