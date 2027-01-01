import {test} from 'node:test';
import assert from 'node:assert/strict';
import {cloudflareHeaders,workerMultipart,readCloudflareResponse} from './zeref-private-brain-cf-api.mjs';
test('explicit multipart filenames, media types and automatic boundary',async()=>{
 const form=workerMultipart('export default {}',{main_module:'worker.mjs',bindings:[{type:'secret_text',name:'TEST',text:'fixture-only'}]});
 assert.equal(form.get('metadata').name,'metadata.json');assert.equal(form.get('metadata').type,'application/json');
 assert.equal(form.get('worker.mjs').name,'worker.mjs');assert.equal(form.get('worker.mjs').type,'application/javascript+module');
 const h=cloudflareHeaders('fixture-token',form);assert.equal(h.authorization,'Bearer fixture-token');assert.equal(h.accept,'application/json');
 assert.equal(h['content-type'],undefined);
 const req=new Request('https://api.cloudflare.com/client/v4/accounts/fixture/workers/scripts/fixture',{method:'PUT',headers:h,body:form});
 assert.match(req.headers.get('content-type'),/^multipart\/form-data; boundary=/);
});
test('403 diagnostics classify transport but never retain secret or error message',async()=>{
 const html=new Response('<html>fixture-secret</html>',{status:403,headers:{'content-type':'text/html','cf-mitigated':'challenge'}});
 const a=await readCloudflareResponse(html);
 assert.deepEqual(a.diagnostic,{responseFormat:'html',parsedJson:false,challenge:true,providerCodes:[]});
 const json=Response.json({success:false,errors:[{code:10000,message:'fixture-secret'},{code:'not integer'}]},{status:403});
 const b=await readCloudflareResponse(json);
 assert.deepEqual(b.diagnostic,{responseFormat:'json',parsedJson:true,challenge:false,providerCodes:[10000]});
 assert.ok(!JSON.stringify(b.diagnostic).includes('fixture-secret'));
});
