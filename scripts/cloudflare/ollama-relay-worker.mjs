import { DurableObject } from "cloudflare:workers";
import { handle, reserveSlot } from "./ollama-relay-core.mjs";
export class RelayQuota extends DurableObject {
  constructor(ctx,env){super(ctx,env);this.ctx.storage.sql.exec("CREATE TABLE IF NOT EXISTS calls(kind TEXT NOT NULL, ts INTEGER NOT NULL)");}
  reserve(kind){return this.ctx.storage.transactionSync(()=>reserveSlot(this.ctx.storage.sql,kind));}
}
export default {fetch(request,env){return handle(request,kind=>env.RELAY_QUOTA.getByName("global-v1").reserve(kind));}};
