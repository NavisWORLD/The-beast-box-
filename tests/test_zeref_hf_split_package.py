import json, tempfile, unittest
from pathlib import Path
try:from scripts.zeref_hf_split_package import make,verify,digest,HF_SOURCE,HF_SHA
except ModuleNotFoundError:from zeref_hf_split_package import make,verify,digest,HF_SOURCE,HF_SHA

class Tests(unittest.TestCase):
 def test_manifest_and_fail_closed(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);r=root/'input';r.mkdir();(r/'split-shadow').mkdir()
   sha='a'*64;step=60464
   pin=root/'pin.json';pin.write_text(json.dumps({'checkpoint_sha256':sha,'training_steps':step}))
   base=root/'base.json';base.write_text(json.dumps({'provenance':{'checkpoint_sha256':sha,'training_steps':step},'onnx':{'sha256':'b'*64},'tokenizer':{'sha256':'c'*64},'dims':{'x':1}}))
   specs={}
   for n,b in [('native-pre-loop.onnx',b'abc'),('native-post-loop.onnx',b'def')]:
    (r/'split-shadow'/n).write_bytes(b);specs[n]={'bytes':len(b),'sha256':digest(b)}
   (r/'split-shadow/export-receipt.json').write_text(json.dumps({'checkpoint':sha,'base_parameters':49994832,'graphs':specs}))
   (r/'hf-loop-pass.onnx').write_bytes(b'ghi');(r/'hf-loop-pass.onnx.receipt.json').write_text(json.dumps({'source_revision':HF_SOURCE,'source_sha256':HF_SHA,'cases':[{}]*12,'max_absolute':1e-6,'bytes':3,'onnx_sha256':digest(b'ghi')}))
   w={'checkpoint':sha,'workerRevision':'d'*40,'guestIsolation':True,'realmTeardown':True,'stagedTransfer':True,'productionRouted':False,'durableWrites':0,'results':[{'selectedTokensEvaluated':4}]*2,'core':{'scratchEqual':True,'initialUnchanged':True,'accounting':{'evaluatedSelectedTokens':4,'selectedTokens':4,'diagnosticPositions':9,'evaluatedPositions':9},'loop46':{'executedPassesMeasured':True}}}
   (r/'worker-proof.json').write_text(json.dumps(w));out=root/'release'
   m=make(r,pin,base,out,'42','e'*40);self.assertEqual(m['aggregate']['bytes'],9);self.assertEqual(m['aggregate']['sha256'],digest(b'abcghidef'));self.assertEqual(m,verify(out,pin,base))
   x=out/'hf-pre.onnx.part00';x.write_bytes(b'bad')
   with self.assertRaises(ValueError):verify(out,pin,base)
   x.write_bytes(b'abc');(out/'unexpected').write_text('unexpected')
   with self.assertRaises(ValueError):verify(out,pin,base)
   (out/'unexpected').unlink();pin.write_text(json.dumps({'checkpoint_sha256':'f'*64,'training_steps':step}))
   with self.assertRaises(ValueError):verify(out,pin,base)
if __name__=='__main__':unittest.main()
