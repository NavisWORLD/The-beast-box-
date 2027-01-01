// Cloudflare REST upload shape and redacted diagnostics. No credentials in returned messages.
export function cloudflareHeaders(token,body){
 if(typeof token!=='string'||!token)throw Error('CLOUDFLARE_TOKEN_REQUIRED');
 return {authorization:'Bearer '+token,accept:'application/json','User-Agent':'NavisWORLD-Zeref-PrivateBrain/1.0',...body instanceof FormData?{}:body?{'content-type':'application/json'}:{}};
}
export function workerMultipart(source,metadata){
 const form=new FormData();
 form.append('metadata',new Blob([JSON.stringify(metadata)],{type:'application/json'}),'metadata.json');
 form.append('worker.mjs',new Blob([source],{type:'application/javascript+module'}),'worker.mjs');
 return form;
}
export async function readCloudflareResponse(response){
 const contentType=response.headers.get('content-type')||'';
 const responseFormat=/json/i.test(contentType)?'json':/html/i.test(contentType)?'html':'other';
 let body;try{body=await response.json();}catch{}
 return {body,diagnostic:{responseFormat,parsedJson:body!==undefined,
   challenge:response.headers.get('cf-mitigated')==='challenge',
   providerCodes:Array.isArray(body?.errors)?body.errors.map(e=>e?.code).filter(Number.isSafeInteger).slice(0,5):[]}};
}
