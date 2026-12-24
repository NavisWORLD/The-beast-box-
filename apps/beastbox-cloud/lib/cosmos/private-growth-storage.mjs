/** Storage selection and credential-free diagnostics for the scheduled
 * opt-in private Cosmos growth worker.
 *
 * Regression context: before the dual-peer Azure merge (da13f33a,
 * 2026-12-16) the legacy storageConfig() resolver preferred the container
 * SAS URL credential over the connection string. The peer-pinned resolver
 * lists the connection string first, so this worker silently switched to
 * a different credential (and possibly a different peer) and has failed
 * closed on every scheduled run since. Selection here restores the exact
 * pre-regression target for this worker only: the container SAS URL
 * candidate when present, otherwise the first candidate. Auth fallbacks
 * are attached only for candidates on the same account and container, so
 * a credential from one peer can never serve another peer's traffic.
 */
export function selectPrivateGrowthStorage(candidates){
 if(!Array.isArray(candidates)||!candidates.length)return null;
 const primary=candidates.find(candidate=>candidate?.slot==='containerSasUrl')||candidates[0];
 const fallbacks=candidates.filter(candidate=>
  candidate!==primary&&candidate?.account===primary.account&&candidate?.container===primary.container);
 return {...primary,fallbacks};
}

const safeLabel=value=>
 typeof value==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(value)?value:null;

/** Error name, Azure/internal error code, and HTTP status only. Never the
 * exception message, a URL, a SAS signature, or any credential value. */
export function safePrivateGrowthError(error){
 const name=safeLabel(error?.name)||'Error';
 const code=safeLabel(error?.code);
 const candidate=Number.isInteger(error?.statusCode)?error.statusCode:error?.status;
 const httpStatus=Number.isInteger(candidate)&&candidate>=100&&candidate<=599?candidate:null;
 return {error_name:name,error_code:code,http_status:httpStatus};
}
