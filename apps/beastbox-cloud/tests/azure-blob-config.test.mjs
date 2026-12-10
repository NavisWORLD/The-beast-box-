import test from 'node:test';
import assert from 'node:assert/strict';
import {storageConfig} from '../lib/cosmos/azure-blob.mjs';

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
