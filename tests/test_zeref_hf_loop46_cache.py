from types import SimpleNamespace
import pytest
import torch
try:
    from beastbox.zeref_hf_loop46_cache import HFCausalLoop,PassCache
    from beastbox.zeref_hf_loop46 import HuggingFaceLoop46,HaltUnit
    from models.rawrphos.architecture.model import RawrphosConfig,RawrphosLM,Block
except ModuleNotFoundError:
    from zeref_hf_loop46_cache import HFCausalLoop,PassCache
    from zeref_hf_loop46 import HuggingFaceLoop46,HaltUnit
    from rawrphos.architecture.model import RawrphosConfig,RawrphosLM,Block

def test_mixed_halt_carries_only_suffix_and_skips():
    base=side=SimpleNamespace(training=False)
    called=[]
    def fake(side,h0,hp,s,cond,k,old):
        called.append(k);n=old.key.shape[2]
        b=h0.shape[0];val=float(k+1)
        c=PassCache(torch.cat((old.key,torch.full((b,4,1,64),val)),2),
                    torch.cat((old.value,torch.full((b,4,1,64),val+10)),2),
                    torch.cat((old.state,torch.full((b,1,54),val+20)),1))
        lam=torch.tensor([[.99],[.1 if k<2 else .99]])
        return hp+val,s+val,torch.zeros((b,1)),lam,h0.new_full(h0.shape,val),c
    c=HFCausalLoop(base,side,mode='hard',tau=.9,executor=fake)
    old=tuple(PassCache(torch.full((2,4,2,64),float(k+50)),torch.full((2,4,2,64),float(k+60)),torch.full((2,2,54),float(k+70))) for k in range(4))
    h=torch.zeros((2,1,256));s=torch.zeros((2,1,54));cond=torch.zeros((2,62))
    y,cache,n,used=c._token(h,s,cond,old)
    assert called==[0,1,2] and n==3 and used.tolist()==[[1],[3]]
    assert y[:,0,0].tolist()==[1.,3.]
    for k,p in enumerate(cache):
        assert torch.equal(old[k].key,p.key[:,:,:2])
        assert torch.equal(old[k].value,p.value[:,:,:2])
        assert torch.equal(old[k].state,p.state[:,:2])
        assert p.key[0,0,-1,0].item()==1
        assert p.key[1,0,-1,0].item()==min(k+1,3)
        assert p.value[0,0,-1,0].item()==11
        assert p.state[0,-1,0].item()==21

@pytest.fixture(scope='module')
def house():
    torch.manual_seed(73631);torch.set_num_threads(2)
    c=RawrphosConfig(n_layers=46,n_heads=4,d_model=256,ffn_hidden=414,vocab_size=64,hebbian=True,state_mode='tri',cond54=True,cond54_direct=True,cond_extra_dim=8)
    m=RawrphosLM(c).eval();v=torch.nn.Module()
    v.loop=Block(c,final=False);v.input_link=torch.nn.Linear(256,256,bias=False);v.pass_embed=torch.nn.Parameter(torch.zeros(4,256));v.loop_out=torch.nn.Linear(256,256,bias=False);v.halt=HaltUnit()
    return m,HuggingFaceLoop46(m,v.state_dict()).eval()

def test_actual_native_prefill_decode_and_scope(house):
    m,s=house;ids=torch.tensor([[2,3,4,5]]);cond=torch.zeros((1,62))
    for mode in ['none','fixed','soft','hard']:
        c=HFCausalLoop(m,s,mode=mode,tau=.01)
        ref,rc=c.advance(ids,scope=object(),condition62=cond)
        scope=object();x,xc=c.advance(ids[:,:3],scope=scope,condition62=cond)
        last,hc=c.advance(ids[:,3:],scope=scope,cache=xc,condition62=cond)
        torch.testing.assert_close(torch.cat((x['logits'],last['logits']),1),ref['logits'],rtol=2e-4,atol=3e-5)
        torch.testing.assert_close(hc.base[-1]['hebbian_fast'],rc.base[-1]['hebbian_fast'],rtol=2e-4,atol=3e-5)
        assert xc.positions==3 and hc.positions==4
        assert last['telemetry'][-2]['durable_writes']==0
        if mode=='hard':assert last['telemetry'][-2]['executed_passes']==[1]
        with pytest.raises(ValueError):c.advance(ids[:,3:],scope=object(),cache=hc,condition62=cond)
        with pytest.raises(ValueError):c.advance(ids[:,3:],scope=scope,cache=hc,condition62=cond+0.1)
