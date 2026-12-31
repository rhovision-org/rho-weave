import assert from 'node:assert/strict';
import {readFile,readdir} from 'node:fs/promises';
import {createHash, webcrypto} from 'node:crypto';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
if(!globalThis.crypto)globalThis.crypto=webcrypto;
const dir=resolve(process.argv[2]), assets=resolve(dir,'assets');
const names=await readdir(assets);
const bytes=async name=>{assert(names.includes(name));const body=await readFile(resolve(assets,name));assert.equal(name.split('.')[1],createHash('sha256').update(body).digest('hex').slice(0,16));return body};
for(const name of names)await bytes(name);
const data=JSON.parse(await bytes(names.find(n=>n.startsWith('walkthrough.'))));
for(const f of Object.values(data.files))assert.equal(createHash('sha256').update(await bytes(f.file)).digest('hex'),f.sha256);
const html=await readFile(resolve(dir,'index.html'),'utf8');
for(const m of html.matchAll(/(?:src|href)="assets\/([^"#]+)"/g))await bytes(m[1]);
const app=names.find(n=>n.startsWith('app.'));
const {actionLabel}=await import(pathToFileURL(resolve(assets,app)));
assert.equal(actionLabel('reserve_all_a'),'reserve all');
assert.equal(actionLabel('issue_a'),'issue');
const runtime=names.find(n=>n.startsWith('policy-runtime.'));
const {PolicySession}=await import(pathToFileURL(resolve(assets,runtime)));
for(const [name,expected] of [['lost',2],['cold',4]]){
 const trace=data.cases[name];assert.equal(trace.steps.length,expected);
 const session=await PolicySession.fromVerifiedBytes(await bytes(data.files.policy.file),trace.initial,data.modelHash,data.files.policy.sha256);
 let rank=trace.rank;
 for(const next of trace.steps){assert(session.allowed().includes(next.action));session.step(next.action,next.observation);assert(next.rank<rank);rank=next.rank;}
 assert(session.done);assert.equal(rank,0);
}
assert.equal(data.blindStatus,'NO_POLICY');assert.equal(data.blindController,false);assert.equal(JSON.parse(await bytes(data.files.blindCertificate.file)).status,'NO_POLICY');
console.log('PASS: all content-addressed assets; lost and fresh verified policy traces; blind refusal');
