// Shadow controller for the three actual C132 ONNX graphs.
// No storage/network or public Talk route; supplied sessions are read-only.
const D=256,W=54,H=4,DH=64,F=32,L=46;
const f32=Math.fround;
const finite=a=>a.every(Number.isFinite);
const zero=n=>new Float32Array(n);
const mk=(ort,a,dims)=>new ort.Tensor('float32',a,dims);
function blank(ort,p=0){return {key:mk(ort,zero(H*p*DH),[1,H,p,DH]),value:mk(ort,zero(H*p*DH),[1,H,p,DH]),state:mk(ort,zero(p*W),[1,p,W])};}
function appendHeads(old,carry,ort){
  const p=old.dims[2],q=carry.dims[2],out=zero(H*(p+1)*DH);
  if(q!==p+1)throw Error('carry depth length mismatch');
  for(let h=0;h<H;h++){
    out.set(old.data.subarray(h*p*DH,(h+1)*p*DH),h*(p+1)*DH);
    out.set(carry.data.subarray((h*q+q-1)*DH,(h*q+q)*DH),(h*(p+1)+p)*DH);
  }
  return mk(ort,out,[1,H,p+1,DH]);
}
function carryOnly(ort,old,carry){
  const p=old.state.dims[1],q=carry.state.dims[1],state=zero((p+1)*W);
  if(q!==p+1)throw Error('carry state length mismatch');
  state.set(old.state.data);state.set(carry.state.data.subarray((q-1)*W),p*W);
  return {key:appendHeads(old.key,carry.key,ort),value:appendHeads(old.value,carry.value,ort),state:mk(ort,state,[1,p+1,W])};
}
const hash=async(data)=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),x=>x.toString(16).padStart(2,'0')).join('');
export async function createVerifiedShadowGraphs(ort,artifacts){
  // Verify every artifact before session creation, and never use a public
  // URL or guessed source. Caller supplies exact content and expected hash.
  const names=['pre','pass','post'];
  for(const name of names){
    const a=artifacts[name];
    if(!(a?.bytes instanceof ArrayBuffer)||!/^([0-9a-f]{64})$/.test(a.sha256)||await hash(a.bytes)!==a.sha256)throw Error('graph integrity: '+name);
  }
  const sessions={};
  try{
    for(const name of names)sessions[name]=await ort.InferenceSession.create(artifacts[name].bytes,{executionProviders:['wasm']});
    return Object.freeze(sessions);
  }catch(e){
    for(const s of Object.values(sessions))await s.release();
    throw e;
  }
}

export class HFLoopShadowSession {
  #ready;#scope;#busy=false;#closed=false;#cond;#mode;#passes;#tau;#c;#ort;#graphs;
  constructor(ort,graphs,{scope,condition62=null,mode='hard',passes=4,tau=.9}={}){
    if(!scope||typeof scope!=='object')throw Error('explicit isolated scope required');
    if(!['none','fixed','soft','hard'].includes(mode)||!Number.isInteger(passes)||passes<1||passes>4||!Number.isFinite(tau)||tau<=0||tau>1)throw Error('loop parameters');
    const values=condition62===null?zero(62):Float32Array.from(condition62);
    if(values.length!==62||!finite(values)||values.some(x=>Math.abs(x)>1))throw Error('condition shape/range');
    this.#ort=ort;this.#graphs=graphs;this.#scope=scope;this.#cond=mk(ort,values,[1,62]);
    this.#mode=mode;this.#passes=mode==='none'?0:passes;this.#tau=tau;this.#ready=condition62!==null;
    this.#c={positions:0,pk:mk(ort,zero(0),[L,1,H,0,DH]),pv:mk(ort,zero(0),[L,1,H,0,DH]),ps:mk(ort,zero(0),[L,1,0,W]),fast:mk(ort,zero(F*F),[1,F,F]),loop:Array.from({length:this.#passes},()=>blank(ort))};
  }
  async #token(h,s,prior){
    if(!this.#passes)return {h:h.data,loop:[],executed:0,selected:0};
    const ort=this.#ort,loop=[],deltas=[],lambdas=[];
    let hp=h,sp=s,executed=0,selected=this.#passes,survive=1,cum=0,halted=false,last=zero(D);
    for(let k=0;k<this.#passes;k++){
      const p=prior[k];
      if(halted){
        loop.push(carryOnly(ort,p,loop[k-1]));continue;
      }
      const r=await this.#graphs.pass.run({h0:h,hprev:hp,state:sp,condition62:this.#cond,pass_id:new ort.Tensor('int64',BigInt64Array.of(BigInt(k)),[1]),past_key:p.key,past_value:p.value,past_state:p.state,key_mask:new ort.Tensor('bool',new Uint8Array(p.key.dims[2]+1).fill(1),[1,p.key.dims[2]+1])});
      executed++;
      hp=r.h_new;sp=r.s_new;last=r.output_delta.data;
      const lam=r.lambda.data[0];
      if(!Number.isFinite(lam)||lam<0||lam>1||!finite(last))throw Error('nonfinite pass');
      deltas.push(last);lambdas.push(lam);
      loop.push({key:r.present_key,value:r.present_value,state:r.present_state});
      if(this.#mode==='hard'){
        const pk=k<this.#passes-1?f32(lam*survive):survive;
        if(k<this.#passes-1)survive=f32(survive*f32(1-lam));
        cum=f32(cum+pk);
        if(cum>=this.#tau||k===this.#passes-1){halted=true;selected=k+1;}
      }
    }
    if(this.#mode==='soft'){
      last=zero(D);let mass=1;
      for(let k=0;k<this.#passes;k++){
        const p=k<this.#passes-1?f32(lambdas[k]*mass):mass;
        if(k<this.#passes-1)mass=f32(mass*f32(1-lambdas[k]));
        for(let j=0;j<D;j++)last[j]=f32(last[j]+f32(p*deltas[k][j]));
      }
    }
    const out=zero(D);
    for(let j=0;j<D;j++)out[j]=f32(h.data[j]+last[j]);
    return {h:out,loop,executed,selected};
  }
  async feed(scope,ids){
    if(this.#closed||this.#busy||scope!==this.#scope)throw Error('busy, closed or scope mismatch');
    if(!Array.isArray(ids)||ids.length<1||ids.some(x=>!Number.isInteger(x)||x<0||x>=4096)||this.#c.positions+ids.length>2048)throw Error('invalid token batch or context bound');
    this.#busy=true;
    try{
      const c=this.#c,ort=this.#ort,t=ids.length;
      const pre=await this.#graphs.pre.run({ids:new ort.Tensor('int64',BigInt64Array.from(ids,BigInt),[1,t]),pk:c.pk,pv:c.pv,ps:c.ps,condition62:this.#cond});
      if(pre.h0.dims[1]!==t||pre.s0.dims[1]!==t||pre.nk.dims[3]!==c.positions+t)throw Error('pre graph shape');
      let loop=c.loop;const out=zero(t*D),executed=[],selected=[];
      for(let j=0;j<t;j++){
        const x=await this.#token(mk(ort,pre.h0.data.subarray(j*D,(j+1)*D),[1,1,D]),mk(ort,pre.s0.data.subarray(j*W,(j+1)*W),[1,1,W]),loop);
        out.set(x.h,j*D);loop=x.loop;executed.push(x.executed);selected.push(x.selected);
      }
      const post=await this.#graphs.post.run({h:mk(ort,out,[1,t,D]),fast:c.fast});
      if(post.logits.dims[1]!==4096||post.nf.data.length!==F*F||!finite(post.logits.data)||!finite(post.nf.data))throw Error('post graph invalid');
      // Commit only to this ephemeral session after every graph succeeds.
      this.#c={positions:c.positions+t,pk:pre.nk,pv:pre.nv,ps:pre.ns,fast:post.nf,loop};
      return {logits:Float32Array.from(post.logits.data),receipt:{schema:'zeref-hf-split-browser-shadow/v1',mode:this.#mode,conditionPresent:this.#ready,positions:this.#c.positions,evaluatedPositions:t,executedPasses:executed,selectedPasses:selected,durableWrites:0,productionRouted:false}};
    }finally{this.#busy=false;}
  }
  async receipt(scope){
    if(scope!==this.#scope||this.#closed||this.#busy)throw Error('scope');
    return {positions:this.#c.positions,fastSha256:await hash(this.#c.fast.data.buffer.slice(this.#c.fast.data.byteOffset,this.#c.fast.data.byteOffset+this.#c.fast.data.byteLength)),passPositions:this.#c.loop.map(x=>x.key.dims[2]),durableWrites:0};
  }
  close(scope){if(scope!==this.#scope||this.#busy)throw Error('scope/busy');this.#closed=true;this.#c=null;}
}
