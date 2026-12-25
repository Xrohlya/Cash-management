import {readFile} from "node:fs/promises";
import {webcrypto} from "node:crypto";
import vm from "node:vm";
import test from "node:test";
import assert from "node:assert/strict";

test("uncertain write survives a new webview; successful write clears key",async()=>{
 const source=await readFile(new URL("../webapp/static/modules/request-guard.js",import.meta.url),"utf8");
 const values=new Map(),storage={getItem:k=>values.get(k)||null,setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)};
 function guard(){
  const c=vm.createContext({crypto:webcrypto,TextEncoder,localStorage:storage});
  vm.runInContext(source.replace("export function","function"),c);
  return vm.runInContext('createRequestGuard("expense",{initDataUnsafe:{user:{id:1}}})',c);
 }
 const a=guard(),first=await a.claim("private-example-amount");
 const b=guard(),retry=await b.claim("private-example-amount");
 assert.equal(first.id,retry.id);
 assert.ok(![...values.keys(),...values.values()].join(" ").includes("private-example-amount"));
 b.finish(retry);
 const fresh=await guard().claim("private-example-amount");
 assert.notEqual(fresh.id,retry.id);
});
