import test from 'node:test';
import assert from 'node:assert/strict';
import {storageConfig,storageConfigDiagnostics,storagePeerConfig} from '../lib/cosmos/azure-blob.mjs';

const key=Buffer.alloc(32,23).toString('base64');

test('explicit storage account key wins over stale SAS URL and targets the configured account',()=>{
 const cfg=storageConfig({
  AZURE_STORAGE_ACCOUNT_KEY:key,
  AZURE_STORAGE_ACCOUNT_NAME:'beastcosmos',
  AZURE_STORAGE_CONTAINER:'beastbox',
  AZURE_STORAGE_CONTAINER_SAS_URL:'https://oldacct.blob.core.windows.net/old-container?sv=1&sig=stale',
 });
 assert.equal(cfg.mode,'key');
 assert.equal(cfg.account,'beastcosmos');
 assert.equal(cfg.container,'beastbox');
 assert.equal(cfg.containerUrl,'https://beastcosmos.blob.core.windows.net/beastbox');
 assert.equal(cfg.key,key);
});

test('connection string remains supported when no explicit account key is supplied',()=>{
 const cfg=storageConfig({
  AZURE_STORAGE_CONNECTION_STRING:`DefaultEndpointsProtocol=https;AccountName=beastcosmos;AccountKey=${key};EndpointSuffix=core.windows.net`,
  AZURE_STORAGE_CONTAINER:'beastbox',
 });
 assert.equal(cfg.mode,'key');
 assert.equal(cfg.account,'beastcosmos');
 assert.equal(cfg.containerUrl,'https://beastcosmos.blob.core.windows.net/beastbox');
});

test('account SAS token targets the configured account and container',()=>{
 const cfg=storageConfig({
  AZURE_STORAGE_ACCOUNT_NAME:'beastcosmos',
  AZURE_STORAGE_SAS_TOKEN:'sv=2023-11-03&ss=b&srt=sco&sp=rlacwd&sig=redacted',
  AZURE_STORAGE_CONTAINER:'beastbox',
 });
 assert.equal(cfg.mode,'sas');
 assert.equal(cfg.account,'beastcosmos');
 assert.equal(cfg.accountSas,true);
 assert.equal(cfg.containerUrl,'https://beastcosmos.blob.core.windows.net/beastbox');
 assert.equal(cfg.sas,'sv=2023-11-03&ss=b&srt=sco&sp=rlacwd&sig=redacted');
});

test('container SAS URL remains a fallback and retains its own account and container target',()=>{
 const cfg=storageConfig({
  AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted',
 });
 assert.equal(cfg.mode,'sas');
 assert.equal(cfg.account,'beastcosmos');
 assert.equal(cfg.container,'beastbox');
 assert.equal(cfg.containerUrl,'https://beastcosmos.blob.core.windows.net/beastbox');
 assert.equal(cfg.sas,'sv=2023-11-03&sr=c&sp=rlwd&sig=redacted');
});

test('container SAS URL refuses a stale container instead of silently targeting it',()=>{
 const cfg=storageConfigDiagnostics({
  AZURE_STORAGE_CONTAINER:'beastbox',
  AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/old-container?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted',
 });
 assert.equal(cfg.candidates.length,0);
 assert.equal(cfg.invalid[0].errorCode,'CONTAINER_SAS_TARGET_MISMATCH');
 assert.ok(!JSON.stringify(cfg).includes('redacted'));
});

test('account-root SAS URL is scoped to the explicitly configured container',()=>{
 const cfg=storageConfig({
  AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/?sv=2023-11-03&ss=b&srt=sco&sp=rlacwd&sig=redacted',
  AZURE_STORAGE_CONTAINER:'beastbox',
 });
 assert.equal(cfg.mode,'sas');
 assert.equal(cfg.account,'beastcosmos');
 assert.equal(cfg.accountSas,true);
 assert.equal(cfg.container,'beastbox');
 assert.equal(cfg.containerUrl,'https://beastcosmos.blob.core.windows.net/beastbox');
 assert.equal(cfg.sas,'sv=2023-11-03&ss=b&srt=sco&sp=rlacwd&sig=redacted');
});

test('invalid account key and container names fail closed',()=>{
 assert.equal(storageConfig({AZURE_STORAGE_ACCOUNT_KEY:'not-base64',AZURE_STORAGE_ACCOUNT_NAME:'beastcosmos'}),null);
 assert.equal(storageConfig({AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_ACCOUNT_NAME:'bad_name'}),null);
 assert.equal(storageConfig({AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_ACCOUNT_NAME:'beastcosmos',AZURE_STORAGE_CONTAINER:'BadContainer'}),null);
});

test('peer configs are explicit and never borrow the other peer credentials',()=>{
 const env={
  AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/?sv=2023-11-03&ss=b&srt=sco&sp=rlacwd&sig=left',
  AZURE_STORAGE_ACCOUNT_KEY:key,
  AZUREQUANTUMB0AB_STORAGE_CONTAINER_SAS_URL:'https://azurequantumb0ab.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=right'
 };
 const left=storagePeerConfig('beastcosmos',env);
 const right=storagePeerConfig('azurequantumb0ab',env);
 assert.equal(left.account,'beastcosmos');
 assert.equal(left.container,'beastbox');
 assert.equal(left.peer,'beastcosmos');
 assert.equal(right.account,'azurequantumb0ab');
 assert.equal(right.container,'beastbox');
 assert.equal(right.peer,'azurequantumb0ab');
 assert.equal(right.sas,'sv=2023-11-03&sr=c&sp=rlwd&sig=right');
 assert.equal(storagePeerConfig('unknown',env),null);
});
test('peer config rejects credentials that point at the opposite account',()=>{
 assert.equal(storagePeerConfig('beastcosmos',{
  BEASTCOSMOS_STORAGE_CONTAINER_SAS_URL:'https://azurequantumb0ab.blob.core.windows.net/beastbox?sv=1&sig=wrong'
 }),null);
 assert.equal(storagePeerConfig('azurequantumb0ab',{
  AZUREQUANTUMB0AB_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/beastbox?sv=1&sig=wrong'
 }),null);
});


test('container-scoped SAS token is isolated to the configured Cosmos peer and container',()=>{
 const cfg=storagePeerConfig('cosmosq95dn3zbxi',{
  COSMOSQ95DN3ZBXI_STORAGE_CONTAINER_SAS_TOKEN:'sv=2023-11-03&sr=c&sp=rlcw&sig=redacted',
  COSMOSQ95DN3ZBXI_STORAGE_CONTAINER:'beastbox-eternity',
  AZURE_STORAGE_ACCOUNT_KEY:key,
  AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/beastbox?sv=1&sig=wrong-peer'
 });
 assert.equal(cfg.account,'cosmosq95dn3zbxi');
 assert.equal(cfg.container,'beastbox-eternity');
 assert.equal(cfg.peer,'cosmosq95dn3zbxi');
 assert.equal(cfg.accountSas,false);
 assert.equal(cfg.sas,'sv=2023-11-03&sr=c&sp=rlcw&sig=redacted');
});

test('Cosmos Eternity peer preserves account-level SAS scope markers without changing its pinned target',()=>{
 const cfg=storagePeerConfig('cosmosq95dn3zbxi',{
  COSMOSQ95DN3ZBXI_STORAGE_CONTAINER_SAS_TOKEN:'sv=2023-11-03&ss=b&srt=sco&sp=rlacwd&sig=redacted',
  COSMOSQ95DN3ZBXI_STORAGE_CONTAINER:'beastbox-eternity',
 });
 assert.equal(cfg.account,'cosmosq95dn3zbxi');
 assert.equal(cfg.container,'beastbox-eternity');
 assert.equal(cfg.accountSas,true);
 assert.equal(cfg.sas,'sv=2023-11-03&ss=b&srt=sco&sp=rlacwd&sig=redacted');
});

test('Cosmos peer never borrows a primary peer credential when its own token is absent',()=>{
 const cfg=storagePeerConfig('cosmosq95dn3zbxi',{
  AZURE_STORAGE_ACCOUNT_KEY:key,
  AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/beastbox?sv=1&sig=wrong-peer'
 });
 assert.equal(cfg,null);
});
