import json
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import zeref_dictionary_publication as pub

REPO = 'NavisWORLD/The-beast-box-'
RUN = 123
BRANCH = pub.PREFIX + str(RUN)
HEAD = '1' * 40
PARENT = '2' * 40
AUDIT_PARENT = '3' * 40
CURRENT = '4' * 40
RECEIPT = pub.SHELF + f'receipts/dictionary-ingest-{RUN}.json'

def row(word):
    return {'word': word, 'definition': 'A source backed definition.',
            'part_of_speech': 'Noun', 'source': 'wiktionary',
            'source_url': f'https://en.wiktionary.org/wiki/{word}',
            'license': 'CC-BY-SA-4.0'}

def dump(rows):
    return ''.join(json.dumps(r) + '\n' for r in rows)

class Fake:
    def __init__(self):
        self.calls = []
        self.prs = []
        self.refs = f'{HEAD}\trefs/heads/{BRANCH}\n'
        self.parent = PARENT
        self.fetch_head = None
        self.cursor_changes = set()
        self.source_changes = set()
        self.touched = {pub.SHELF + 'entries.jsonl', pub.SHELF + 'manifest.json', RECEIPT}
        self.source = {'id': RUN, 'head_sha': PARENT, 'head_branch': 'main',
                       'status': 'completed', 'conclusion': 'failure', 'path': pub.WORKFLOW}
        entry_file = pub.SHELF + 'entries.jsonl'
        self.files = {(PARENT, "evidence/zeref-self-study/heldout-hashes.json"): json.dumps({"hashes": ["a"*64], "oracle_unique_normalized": 1}),
                      (PARENT, entry_file): dump([row('oldword')]),
                      (HEAD, entry_file): dump([row('oldword'), row('newword')]),
                      (HEAD, pub.SHELF + 'manifest.json'): json.dumps({'entries': 2}),
                      (HEAD, RECEIPT): json.dumps({'ingested': 1, 'no_fit': [], 'counts': {'entries': 2}})}
    def __call__(self, *cmd):
        self.calls.append(cmd)
        if cmd[:3] == ('gh','pr','list'): return json.dumps(self.prs)
        if cmd[:2] == ('gh','api'): return json.dumps(self.source)
        if cmd[:3] == ('git','ls-remote','--heads'): return self.refs
        if cmd[:3] == ('git','fetch','--depth=2'):
            self.fetch_head = HEAD; return ''
        if cmd[:3] == ('git','fetch','--depth=1'):
            self.fetch_head = cmd[-1]; return ''
        if cmd == ('git','rev-parse','FETCH_HEAD'): return self.fetch_head + '\n'
        if cmd == ('git','rev-parse',HEAD+'^'): return self.parent + '\n'
        if cmd[:3] == ('git','diff','--name-only'):
            if cmd[3:5] == (PARENT,HEAD): return '\n'.join(sorted(self.touched))
            if list(cmd[6:]) == pub.CURSOR: return '\n'.join(sorted(self.cursor_changes))
            if list(cmd[6:]) == pub.SOURCE: return '\n'.join(sorted(self.source_changes))
        if cmd[:3] == ('git','ls-tree','--name-only'):
            commit,path=cmd[3],cmd[-1];return path+'\n' if (commit,path) in self.files else ''
        if cmd[:2] == ('git','show'):
            commit,path=cmd[2].split(':',1);return self.files[(commit,path)]
        raise AssertionError(cmd)


def test_open_pr_is_noop_before_any_git_fetch():
    f=Fake();f.prs=[{'number':42,'headRefName':BRANCH,'state':'OPEN','headRefOid':HEAD}]
    assert pub.classify(REPO,CURRENT,f)['mode']=='wait_open'
    assert len(f.calls)==1


def test_failed_run_preserved_exact_reuse_no_semantic_claim():
    f=Fake();r=pub.classify(REPO,CURRENT,f)
    assert r['mode']=='reuse' and r['branch']==BRANCH and r['head']==HEAD
    assert r['added']==1 and r['entries']==2 and r['semantic_audit_required']


def test_closed_deleted_audit_branch_owner_veto_checks_original_run_cursor():
    f=Fake();f.refs='';f.parent=AUDIT_PARENT
    f.prs=[{'number':42,'headRefName':BRANCH,'state':'CLOSED','headRefOid':HEAD,'mergedAt':None}]
    r=pub.classify(REPO,CURRENT,f)
    assert r['mode']=='owner_veto' and r['pr_number']==42
    assert any(c[-1]=='refs/pull/42/head' for c in f.calls)
    assert any(c[-1]==PARENT for c in f.calls if c[:2]==('git','fetch'))


def test_new_accepted_cursor_supersedes_old_candidate_not_vetoed():
    f=Fake();f.cursor_changes={pub.SHELF+'entries.jsonl'}
    assert pub.classify(REPO,CURRENT,f)['mode']=='new'


def test_same_cursor_changed_source_holds_owner_review_instead_of_ingest():
    f=Fake();f.source_changes={'scripts/zeref_dictionary_shelf.py'}
    assert pub.classify(REPO,CURRENT,f)['mode']=='owner_review'


@pytest.mark.parametrize('mutation', ['deleted','duplicate','wrong_receipt','changed_denominator','past_receipt','heldout','outside'])
def test_candidate_validation_fails_closed(mutation):
    f=Fake();path=pub.SHELF+'entries.jsonl'
    if mutation=='deleted':f.files[(HEAD,path)]=dump([row('newword')])
    elif mutation=='duplicate':f.files[(HEAD,path)]=dump([row('oldword'),row('oldword')])
    elif mutation=='wrong_receipt':f.files[(HEAD,RECEIPT)]=json.dumps({'ingested':99,'no_fit':[],'counts':{'entries':2}})
    elif mutation=='changed_denominator':f.touched.add(pub.SHELF+'whole-set-wordlist.txt')
    elif mutation=='past_receipt':f.touched.add(pub.SHELF+'receipts/an-older-receipt.json')
    elif mutation=='heldout':
        from zeref_educational_screen import prompt_hash
        f.files[(PARENT,'evidence/zeref-self-study/heldout-hashes.json')]=json.dumps({'hashes':[prompt_hash('What does newword mean?')],'oracle_unique_normalized':1})
    else:f.touched.add('outside.txt')
    assert pub.classify(REPO,CURRENT,f)['mode']=='owner_review'


def test_workflow_retry_scope_and_owner_handoff():
    wf=(ROOT/'.github/workflows/zeref-dictionary-ingest.yml').read_text()
    assert "steps.preflight.outputs.mode == 'new'" in wf
    assert "steps.preflight.outputs.mode == 'reuse'" in wf
    assert 'secrets.ZEREF_PR_TOKEN || github.token' in wf
    assert 'PENDING_OWNER_PR' in wf and 'No duplicate or reopen' in wf
    assert 'Preserved handoff is the designed outcome' in wf
    assert 'cancel-in-progress: false' in wf
    assert 'gh pr merge' not in wf and 'gh secret' not in wf
