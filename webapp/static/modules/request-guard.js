// Protect an uncertain write across reloads without persisting amounts or comments.
// Only a confirmed response clears a request. Repeated identical legitimate writes
// after confirmation receive fresh IDs; no request is replayed automatically.
export function createRequestGuard(scope, telegram) {
  const inFlight = new Map();
  const userId = telegram?.initDataUnsafe?.user?.id;
  const prefix = userId ? `cash-write:${userId}:${scope}:` : null;
  return {
    async claim(signature) {
      let key=null, id=inFlight.get(signature);
      if(prefix && globalThis.crypto?.subtle) {
        try {
          const hash=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(signature));
          key=prefix+[...new Uint8Array(hash)].map(b=>b.toString(16).padStart(2,"0")).join("");
          id=id||localStorage.getItem(key);
        } catch (_) { key=null; }
      }
      if(!id)id=crypto.randomUUID?crypto.randomUUID():`${Date.now()}-${Math.random()}`;
      inFlight.set(signature,id);
      try{if(key)localStorage.setItem(key,id);}catch(_){}
      return {id,signature,key};
    },
    finish(ticket) {
      if(inFlight.get(ticket.signature)===ticket.id)inFlight.delete(ticket.signature);
      try{if(ticket.key&&localStorage.getItem(ticket.key)===ticket.id)localStorage.removeItem(ticket.key);}catch(_){}
    },
  };
}
