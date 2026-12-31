import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {PolicySession} from './policy.mjs';
const table=JSON.parse(readFileSync(process.argv[2],'utf8'));
const s=new PolicySession(table,'unknown',table.model_sha256);
assert.deepEqual(s.allowed(),['refresh']);
assert.throws(()=>s.step('abort-local','decision'));
s.step('refresh','committed'); assert.deepEqual(s.allowed(),['commit-local']);
s.step('commit-local','decision'); assert.equal(s.done,true);
const t=new PolicySession(table,'unknown',table.model_sha256); assert.throws(()=>t.step('refresh','unexpected')); assert.deepEqual(t.allowed(),[]);
assert.throws(()=>new PolicySession(table,'unknown','wrong-hash'));
console.log('JavaScript runtime: assertions passed');
const bad=structuredClone(table); const first=bad.nodes[bad.initial.unknown]; first.actions.refresh.committed=bad.initial.unknown;
assert.throws(()=>new PolicySession(bad,'unknown',table.model_sha256));
const bytes=readFileSync(process.argv[2]);
if(globalThis.crypto?.subtle){
  const {createHash}=await import('node:crypto');
  const digest=createHash('sha256').update(bytes).digest('hex');
  const checked=await PolicySession.fromVerifiedBytes(bytes,'unknown',table.model_sha256,digest);
  assert.deepEqual(checked.allowed(),['refresh']);
  await assert.rejects(PolicySession.fromVerifiedBytes(bytes,'unknown',table.model_sha256,'0'.repeat(64)));
  // Mutation after the asynchronous digest begins must not replace the bytes
  // parsed under the expected digest. ArrayBuffer views used to alias storage.
  const old=JSON.stringify({format:1,model_sha256:table.model_sha256,initial:{old:"0"},nodes:{"0":{rank:0,actions:{}}}});
  const changed=old.replace('"old"','"new"');
  const original=new TextEncoder().encode(old);
  const changedBytes=new TextEncoder().encode(changed);
  assert.equal(original.byteLength,changedBytes.byteLength);
  const oldHash=createHash('sha256').update(original).digest('hex');
  const buffer=original.slice().buffer;
  const originalSession=PolicySession.fromVerifiedBytes(buffer,'old',table.model_sha256,oldHash);
  new Uint8Array(buffer).set(changedBytes);
  assert.equal((await originalSession).done,true);
  const other=original.slice().buffer;
  const changedSession=PolicySession.fromVerifiedBytes(other,'new',table.model_sha256,oldHash);
  new Uint8Array(other).set(changedBytes);
  await assert.rejects(changedSession,/initial observation mismatch/);
  await assert.rejects(PolicySession.fromVerifiedBytes([...original],'old',table.model_sha256,oldHash),/invalid policy bytes/);
  await assert.rejects(PolicySession.fromVerifiedBytes('not bytes','old',table.model_sha256,oldHash),/invalid policy bytes/);
  console.log('Artifact digest and immutable byte-snapshot checks passed');
}
