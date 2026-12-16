#!/usr/bin/env node
/**
 * Read-only credential cross-matrix diagnostic.
 *
 * Tries every configured storage credential against every Blob account and
 * each Cosmos key against both Cosmos hosts, read-only only: listContainers
 * at account scope, getContainerProperties at container scope, GET /dbs for
 * Cosmos. No writes, no deletes, no container creation, no data mutation.
 *
 * A credential that authenticates to a different account than its slot
 * name suggests is a FINDING, recorded here. It is never rewired into any
 * production path by this script. Peer isolation still stands for runtime
 * paths; this matrix is diagnostics only.
 *
 * Safety: values stay inside the runner as masked env vars. This script
 * never prints, logs, or writes any credential value or fragment. Output
 * is status codes, classifications, and account labels only. A cell that
 * returns 401/403 is evidence, not failure: the script exits 0 as long as
 * every cell is reported. Debug logging is never enabled.
 *
 * Parser rows run each value through every credential parser (account-key
 * shape, connection-string parser, SAS token parser, SAS URL parser) and
 * report which parser accepts it. That subsumes the connection-string
 * shape classification: the parser results say what the connection
 * string actually is.
 */
import {createHmac} from 'node:crypto';
import {mkdirSync,writeFileSync} from 'node:fs';
import {dirname} from 'node:path';
import {BlobServiceClient,StorageSharedKeyCredential,ContainerClient} from '@azure/storage-blob';
import {AzureSASCredential} from '@azure/core-auth';
import {classifyConnectionString} from '../apps/beastbox-cloud/lib/cosmos/azure-blob.mjs';

const ACCOUNTS=['azurequantumb0ab','beastcosmos','cosmosq95dn3zbxi'];
const CONTAINERS={azurequantumb0ab:'beastbox',beastcosmos:'beastbox',cosmosq95dn3zbxi:'beastbox-eternity'};
const COSMOS_HOSTS=['navi.documents.azure.com','cosmosq95dn3zbxi.documents.azure.com'];

// Slot name is the GitHub secret name. env is the neutral runner variable
// the workflow maps that secret into. kind selects the probe shape.
const SLOTS=[
 {slot:'AZURE_STORAGE_ACCOUNT_KEY',env:'MATRIX_AZURE_STORAGE_ACCOUNT_KEY',kind:'key'},
 {slot:'AZUREQUANTUMB0AB_STORAGE_ACCOUNT_KEY',env:'MATRIX_AZUREQUANTUMB0AB_STORAGE_ACCOUNT_KEY',kind:'key'},
 {slot:'AZURE_STORAGE_CONNECTION_STRING',env:'MATRIX_AZURE_STORAGE_CONNECTION_STRING',kind:'connection-string'},
 {slot:'AZURE_STORAGE_CONNECTION_STRING_AS_ACCOUNT_KEY',env:'MATRIX_AZURE_STORAGE_CONNECTION_STRING_AS_ACCOUNT_KEY',kind:'key'},
 {slot:'AZURE_STORAGE_SAS_TOKEN',env:'MATRIX_AZURE_STORAGE_SAS_TOKEN',kind:'sas-token'},
 {slot:'AZURE_STORAGE_CONTAINER_SAS_URL',env:'MATRIX_AZURE_STORAGE_CONTAINER_SAS_URL',kind:'sas-url'},
 {slot:'COSMOSQ95DN3ZBXI_STORAGE_ACCOUNT_KEY',env:'MATRIX_COSMOSQ95DN3ZBXI_STORAGE_ACCOUNT_KEY',kind:'key'},
 {slot:'COSMOSQ95DN3ZBXI_STORAGE_SAS_TOKEN',env:'MATRIX_COSMOSQ95DN3ZBXI_STORAGE_SAS_TOKEN',kind:'sas-token'},
 {slot:'COSMOSQ95DN3ZBXI_STORAGE_SAS_URL_blobendpoint',env:'MATRIX_COSMOSQ95DN3ZBXI_STORAGE_SAS_URL_BLOBENDPOINT',kind:'sas-url'},
 {slot:'COSMOSQ95DN3ZBXI_STORAGE_CONTAINER_SAS_URL',env:'MATRIX_COSMOSQ95DN3ZBXI_STORAGE_CONTAINER_SAS_URL',kind:'sas-url'},
 {slot:'COSMOSQ95DN3ZBXI_STORAGE_CONTAINER_SAS_TOKEN',env:'MATRIX_COSMOSQ95DN3ZBXI_STORAGE_CONTAINER_SAS_TOKEN',kind:'sas-token'},
];
const COSMOS_KEYS=[
 {slot:'NAVI_COSMOS_KEY',env:'MATRIX_NAVI_COSMOS_KEY'},
 {slot:'AZURE_COSMOS_KEY',env:'MATRIX_AZURE_COSMOS_KEY'},
];

const valueOf=slot=>String(process.env[slot.env]||'').trim();
const safeCode=code=>/^[A-Za-z][A-Za-z0-9]{0,79}$/.test(code||'')?code:null;
const safeStatus=error=>Number.isInteger(error?.statusCode)?error.statusCode:null;

function keyShapeOk(value){
 const t=String(value||'').trim();
 return t.length>0&&/^[A-Za-z0-9+/]+={0,2}$/.test(t)&&Buffer.from(t,'base64').length>=32;
}

function sasTokenFields(value){
 const t=String(value||'').trim().replace(/^\?/,'');
 let p;
 try{p=new URLSearchParams(t);}catch{p=new URLSearchParams();}
 const se=p.get('se')||'';
 const expiry=Date.parse(se);
 return {
  has_sig:!!p.get('sig'),has_sv:!!p.get('sv'),has_sp:!!p.get('sp'),
  has_sr:!!p.get('sr'),has_ss:!!p.get('ss'),has_srt:!!p.get('srt'),
  has_se:!!p.get('se'),expiry_parseable:Number.isFinite(expiry),
  expiry_in_future:Number.isFinite(expiry)&&expiry>Date.now(),
  accepts:!!p.get('sig')&&!!p.get('sv'),
 };
}

function sasUrlFields(value){
 const t=String(value||'').trim();
 try{
  const u=new URL(t);
  const hostOk=u.protocol==='https:'&&u.hostname.endsWith('.blob.core.windows.net');
  const segments=u.pathname.split('/').filter(Boolean);
  return {
   accepts:hostOk&&!!u.search&&!u.username&&!u.password&&!u.hash,
   account:hostOk?u.hostname.slice(0,-'.blob.core.windows.net'.length):null,
   container:segments[0]||null,
   account_root:segments.length===0,
  };
 }catch{
  return {accepts:false,account:null,container:null,account_root:false};
 }
}

// Account named by a connection string: AccountName first, else the
// BlobEndpoint hostname prefix. Null when the value names no account.
// The account name is a label, not a credential value.
function connectionStringAccount(value){
 const raw=String(value||'').trim();
 const kv=Object.fromEntries(raw.split(';').filter(Boolean).map(p=>{const i=p.indexOf('=');return [p.slice(0,i).trim(),p.slice(i+1).trim()];}));
 if(kv.AccountName)return kv.AccountName;
 try{
  const host=new URL(kv.BlobEndpoint||'').hostname;
  return host.endsWith('.blob.core.windows.net')?host.slice(0,-'.blob.core.windows.net'.length):null;
 }catch{return null;}
}

function parserRow(slotDef){
 const value=valueOf(slotDef);
 const classification=classifyConnectionString(value);
 const {kind,errorCode,...shape}=classification;
 return {
  credential_slot:slotDef.slot,
  present:value.length>0,
  key_shape_ok:keyShapeOk(value),
  connection_string:{kind,error_code:errorCode,shape},
  sas_token:sasTokenFields(value),
  sas_url:sasUrlFields(value),
 };
}

async function probeAccountList(account,client){
 try{
  const names=[];
  for await (const item of client.listContainers({maxPageSize:100,abortSignal:AbortSignal.timeout(30000)})){
   if(names.length<100)names.push(item.name);
  }
  return {status:'PASSED',http_status:null,azure_code:null,reason:null,authenticates_to:account,
   container_count_observed:names.length,expected_container_present:names.includes(CONTAINERS[account])};
 }catch(error){
  return {status:'FAILED',http_status:safeStatus(error),azure_code:safeCode(error?.code),reason:null,authenticates_to:null,
   container_count_observed:null,expected_container_present:null};
 }
}

async function probeContainerProps(account,url){
 try{
  const client=new ContainerClient(url);
  const props=await client.getProperties({abortSignal:AbortSignal.timeout(30000)});
  let container=null;
  try{container=new URL(url).pathname.split('/').filter(Boolean).at(-1)||null;}catch{}
  return {status:'PASSED',http_status:null,azure_code:null,reason:null,authenticates_to:account,
   container_count_observed:null,expected_container_present:container===CONTAINERS[account],etag_present:!!props.etag};
 }catch(error){
  return {status:'FAILED',http_status:safeStatus(error),azure_code:safeCode(error?.code),reason:null,authenticates_to:null,
   container_count_observed:null,expected_container_present:null};
 }
}

function cell(slot,account,operation,fields){
 return {credential_slot:slot,target_account:account,operation,...fields};
}

function notConfigured(slot,account,operation){
 return cell(slot,account,operation,{status:'NOT_CONFIGURED',http_status:null,azure_code:null,reason:null,authenticates_to:null,container_count_observed:null,expected_container_present:null});
}

function notApplicable(slot,account,operation,reason,authenticatesTo=null){
 return cell(slot,account,operation,{status:'NOT_APPLICABLE',http_status:null,azure_code:null,reason,authenticates_to:authenticatesTo,container_count_observed:null,expected_container_present:null});
}

async function probeSlot(slotDef,parsers){
 const value=valueOf(slotDef);
 const parser=parsers.find(p=>p.credential_slot===slotDef.slot);
 const cells=[];
 if(!parser.present){
  for(const account of ACCOUNTS)cells.push(notConfigured(slotDef.slot,account,slotDef.kind==='sas-url'?'getContainerProperties':'listContainers'));
  return cells;
 }
 if(slotDef.kind==='key'){
  if(!parser.key_shape_ok){
   for(const account of ACCOUNTS)cells.push(cell(slotDef.slot,account,'listContainers',{status:'INVALID_SHAPE',http_status:null,azure_code:null,reason:'ACCOUNT_KEY_INVALID_SHAPE',authenticates_to:null,container_count_observed:null,expected_container_present:null}));
   return cells;
  }
  for(const account of ACCOUNTS){
   let client;
   try{client=new BlobServiceClient(`https://${account}.blob.core.windows.net`,new StorageSharedKeyCredential(account,value));}
   catch{
    cells.push(cell(slotDef.slot,account,'listContainers',{status:'INVALID_SHAPE',http_status:null,azure_code:null,reason:'ACCOUNT_KEY_INVALID_SHAPE',authenticates_to:null,container_count_observed:null,expected_container_present:null}));
    continue;
   }
   cells.push(cell(slotDef.slot,account,'listContainers',await probeAccountList(account,client)));
  }
  return cells;
 }
 if(slotDef.kind==='connection-string'){
  const named=connectionStringAccount(value);
  if(!named){
   for(const account of ACCOUNTS)cells.push(notApplicable(slotDef.slot,account,'listContainers','CONNECTION_STRING_UNPARSEABLE'));
   return cells;
  }
  for(const account of ACCOUNTS){
   if(account!==named){
    cells.push(notApplicable(slotDef.slot,account,'listContainers',ACCOUNTS.includes(named)?'CONNECTION_STRING_NAMES_ACCOUNT':'CONNECTION_STRING_NAMES_OTHER_ACCOUNT',named));
    continue;
   }
   let client;
   try{client=BlobServiceClient.fromConnectionString(value);}
   catch{
    cells.push(cell(slotDef.slot,account,'listContainers',{status:'INVALID_SHAPE',http_status:null,azure_code:null,reason:'CONNECTION_STRING_CLIENT_REJECTED',authenticates_to:null,container_count_observed:null,expected_container_present:null}));
    continue;
   }
   cells.push(cell(slotDef.slot,account,'listContainers',await probeAccountList(account,client)));
  }
  return cells;
 }
 if(slotDef.kind==='sas-token'){
  const isContainerToken=slotDef.slot==='COSMOSQ95DN3ZBXI_STORAGE_CONTAINER_SAS_TOKEN';
  for(const account of ACCOUNTS){
   if(isContainerToken){
    const token=value.replace(/^\?/,'');
    const url=`https://${account}.blob.core.windows.net/${CONTAINERS[account]}?${token}`;
    try{new URL(url);}catch{
     cells.push(cell(slotDef.slot,account,'getContainerProperties',{status:'INVALID_SHAPE',http_status:null,azure_code:null,reason:'SAS_TOKEN_INVALID_SHAPE',authenticates_to:null,container_count_observed:null,expected_container_present:null}));
     continue;
    }
    cells.push(cell(slotDef.slot,account,'getContainerProperties',await probeContainerProps(account,url)));
   }else{
    const client=new BlobServiceClient(`https://${account}.blob.core.windows.net`,new AzureSASCredential(value.replace(/^\?/,'')));
    cells.push(cell(slotDef.slot,account,'listContainers',await probeAccountList(account,client)));
   }
  }
  return cells;
 }
 // sas-url: a URL names its own account and container, so it can only be
 // tried against that account. Other columns are NOT_APPLICABLE, not faked.
 const urlInfo=parser.sas_url;
 if(!urlInfo.account){
  for(const account of ACCOUNTS)cells.push(notApplicable(slotDef.slot,account,'getContainerProperties','SAS_URL_UNPARSEABLE'));
  return cells;
 }
 for(const account of ACCOUNTS){
  if(account!==urlInfo.account){
   cells.push(notApplicable(slotDef.slot,account,'getContainerProperties',ACCOUNTS.includes(urlInfo.account)?'SAS_URL_NAMES_ACCOUNT':'SAS_URL_NAMES_OTHER_ACCOUNT',urlInfo.account));
   continue;
  }
  if(urlInfo.account_root){
   let client;
   try{client=new BlobServiceClient(value);}
   catch{
    cells.push(cell(slotDef.slot,account,'listContainers',{status:'INVALID_SHAPE',http_status:null,azure_code:null,reason:'SAS_URL_CLIENT_REJECTED',authenticates_to:null,container_count_observed:null,expected_container_present:null}));
    continue;
   }
   cells.push(cell(slotDef.slot,account,'listContainers',await probeAccountList(account,client)));
  }else{
   cells.push(cell(slotDef.slot,account,'getContainerProperties',await probeContainerProps(account,value)));
  }
 }
 return cells;
}

async function probeCosmos(keyDef){
 const key=String(process.env[keyDef.env]||'').trim();
 const rows=[];
 for(const host of COSMOS_HOSTS){
  if(!key){
   rows.push({credential_slot:keyDef.slot,target_host:host,operation:'GET /dbs',status:'NOT_CONFIGURED',http_status:null,databases_visible:null});
   continue;
  }
  try{
   const base=new URL('https://'+host);
   const date=new Date().toUTCString();
   const payload='get\ndbs\n\n'+date.toLowerCase()+'\n\n';
   const signature=createHmac('sha256',Buffer.from(key,'base64')).update(payload,'utf8').digest('base64');
   const authorization=encodeURIComponent('type=master&ver=1.0&sig='+signature);
   const url=new URL('dbs',base.toString().endsWith('/')?base:new URL(base.toString()+'/'));
   const response=await fetch(url,{method:'GET',headers:{authorization,'x-ms-date':date,'x-ms-version':'2018-12-31',accept:'application/json'},signal:AbortSignal.timeout(20000)});
   const body=await response.json().catch(()=>({}));
   rows.push({credential_slot:keyDef.slot,target_host:host,operation:'GET /dbs',status:response.ok?'PASSED':'FAILED',http_status:response.status,databases_visible:Number.isInteger(body._count)?body._count:null});
  }catch{
   rows.push({credential_slot:keyDef.slot,target_host:host,operation:'GET /dbs',status:'FAILED',http_status:null,databases_visible:null});
  }
 }
 return rows;
}

async function main(){
 const parsers=SLOTS.map(parserRow);
 const cells=[];
 for(const slotDef of SLOTS){
  try{cells.push(...await probeSlot(slotDef,parsers));}
  catch{
   for(const account of ACCOUNTS)cells.push(cell(slotDef.slot,account,'listContainers',{status:'FAILED',http_status:null,azure_code:null,reason:'PROBE_ERROR',authenticates_to:null,container_count_observed:null,expected_container_present:null}));
  }
 }
 const cosmos=[];
 for(const keyDef of COSMOS_KEYS)cosmos.push(...await probeCosmos(keyDef));
 const report={
  schema:'beastbox-azure-credential-cross-matrix/v1',
  mode:'read-only',
  at:new Date().toISOString(),
  accounts:ACCOUNTS,
  cells,
  parsers,
  cosmos,
  writes:0,
  deletes:0,
  contents_read:false,
 };
 const output=process.argv[2]||'azure-cross-matrix.json';
 mkdirSync(dirname(output),{recursive:true});
 writeFileSync(output,JSON.stringify(report,null,2)+'\n',{mode:0o600});
 console.log('AZURE_CROSS_MATRIX='+JSON.stringify(report));
}

try{await main();}
catch{
 // The report is the deliverable. If it could not be written at all, say
 // so in one credential-free line and exit non-zero.
 console.log('AZURE_CROSS_MATRIX_FAILED');
 process.exitCode=1;
}
