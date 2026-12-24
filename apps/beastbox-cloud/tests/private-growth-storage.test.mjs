import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import {resolveStorage} from '../lib/cosmos/azure-blob.mjs';
import {selectPrivateGrowthStorage,safePrivateGrowthError} from '../lib/cosmos/private-growth-storage.mjs';

const key=Buffer.alloc(32,23).toString('base64');
const connectionString=`DefaultEndpointsProtocol=https;AccountName=azurequantumb0ab;AccountKey=${key};EndpointSuffix=core.windows.net`;
const peerBSasUrl='https://beastcosmos.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted';
const peerASasUrl='https://azurequantumb0ab.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted';

test('candidates carry their credential slot name only',()=>{
 const {candidates,invalid}=resolveStorage({AZURE_STORAGE_CONTAINER:'beastbox',AZURE_STORAGE_CONNECTION_STRING:connectionString,AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasUrl});
 assert.deepEqual(invalid,[]);
 assert.deepEqual(candidates.map(c=>c.slot),['connectionString','containerSasUrl']);
});

test('private growth restores the pre-regression container SAS URL target',()=>{
 // The peer-pinned resolver lists the connection string first. Before the
 // dual-peer merge the legacy resolver preferred the container SAS URL, so
 // selection must not silently switch this worker to the other peer.
 const {candidates}=resolveStorage({AZURE_STORAGE_CONTAINER:'beastbox',AZURE_STORAGE_CONNECTION_STRING:connectionString,AZURE_STORAGE_CONTAINER_SAS_URL:peerBSasUrl});
 const cfg=selectPrivateGrowthStorage(candidates);
 assert.equal(cfg.slot,'containerSasUrl');
 assert.equal(cfg.account,'beastcosmos');
 assert.equal(cfg.container,'beastbox');
 // The other peer's credential is never attached as an auth fallback.
 assert.deepEqual(cfg.fallbacks,[]);
});

test('same-peer candidates attach as auth fallbacks, other peers never do',()=>{
 const {candidates}=resolveStorage({AZURE_STORAGE_CONTAINER:'beastbox',AZURE_STORAGE_CONNECTION_STRING:connectionString,AZURE_STORAGE_CONTAINER_SAS_URL:peerASasUrl});
 const cfg=selectPrivateGrowthStorage(candidates);
 assert.equal(cfg.slot,'containerSasUrl');
 assert.equal(cfg.account,'azurequantumb0ab');
 assert.deepEqual(cfg.fallbacks.map(c=>c.slot),['connectionString']);
 assert.ok(cfg.fallbacks.every(c=>c.account===cfg.account&&c.container===cfg.container));
});

test('without a container SAS URL the first candidate is kept, empty is null',()=>{
 const {candidates}=resolveStorage({AZURE_STORAGE_CONTAINER:'beastbox',AZURE_STORAGE_CONNECTION_STRING:connectionString});
 const cfg=selectPrivateGrowthStorage(candidates);
 assert.equal(cfg.slot,'connectionString');
 assert.deepEqual(cfg.fallbacks,[]);
 assert.equal(selectPrivateGrowthStorage([]),null);
 assert.equal(selectPrivateGrowthStorage(null),null);
});

test('safe private growth diagnostics retain code and status only',()=>{
 const error=Object.assign(new Error('secret connection string must never be logged'),{code:'AuthenticationFailed',status:403});
 assert.deepEqual(safePrivateGrowthError(error),{error_name:'Error',error_code:'AuthenticationFailed',http_status:403});
 const unsafe=Object.assign(new Error('https://account.blob.core.windows.net/?sig=secret'),{name:'RestError',code:'https://bad.example/?sig=secret',statusCode:403});
 const safe=safePrivateGrowthError(unsafe);
 assert.deepEqual(safe,{error_name:'RestError',error_code:null,http_status:403});
 assert.equal(JSON.stringify(safe).includes('secret'),false);
});

test('scheduled private growth selects storage through the regression guard',async()=>{
 const source=await readFile(new URL('../scripts/private-cosmos-growth.mjs',import.meta.url),'utf8');
 assert.match(source,/selectPrivateGrowthStorage/);
 assert.match(source,/safePrivateGrowthError/);
 assert.doesNotMatch(source,/storageConfig\(/);
 assert.doesNotMatch(source,/primaryStorageConfig/);
});
