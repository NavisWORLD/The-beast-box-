"""Re-score raw generations by normalized exact prompt and whole fact.

Two fresh forms must both pass to count a fact. Never substitute a fresh
matched hit for an absent reference hit, or pass on an empty denominator.
"""
import argparse
import json
from pathlib import Path


def norm(text):
    return " ".join(text.lower().split()).strip(" .!?")


def intersect(reference, final):
    return dict(acquired=len(reference), matched=len(final), retained=len(reference & final),
                meets_80=bool(reference) and 5*len(reference & final) >= 4*len(reference))


def outcomes(root, baseline, panel):
    plan = [row for rows in panel.values() for row in rows]
    expected = {q:(r["role"], r["name"], r["answer"]) for r in plan for q in r["queries"]}
    if len(expected) != 2*len(plan):
        raise ValueError("ambiguous probes")
    def read(phase):
        rows = json.loads(((baseline if phase == "baseline" else root)/(phase+"-native.json")).read_text())
        roles = ["control","taught"] + ([] if phase == "acquire" else ["wash"])
        required = {k:v for k,v in expected.items() if v[0] in roles}
        actual = {r["prompt"]:(r["role"], r["name"], r["answer"]) for r in rows}
        if actual != required or len(actual) != len(rows):
            raise ValueError("probe inventory mismatch")
        return {r["prompt"] for r in rows if norm(r["reply_verbatim"]) == norm(r["answer"])}
    results = {stage:read(stage) for stage in ("baseline","acquire","no_replay","matched")}
    output = {}
    for role, rows in panel.items():
        probes = {q for r in rows for q in r["queries"]}
        hits = {k:v & probes for k,v in results.items() if k != "acquire" or role != "wash"}
        facts = {k:{r["name"] for r in rows if set(r["queries"]) <= v} for k,v in hits.items()}
        item = dict(exact={k:len(v) for k,v in hits.items()}, planned=len(probes),
                    both_forms={k:sorted(v) for k,v in facts.items()})
        if role == "control":
            item["additional_control_hits"] = len(set.union(*hits.values())-hits["baseline"])
        else:
            ref = "acquire" if role == "taught" else "no_replay"
            for name, table in (("query",hits),("fact",facts)):
                item[name] = intersect(table[ref]-table["baseline"],table["matched"]-table["baseline"])
        output[role] = item
    output["retention_only"] = all(output[r][level]["meets_80"] for r in ("taught","wash")
                                   for level in ("query","fact")) and not output["control"]["additional_control_hits"]
    output["promotion_allowed"] = False
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("experiment",type=Path)
    parser.add_argument("baseline",type=Path)
    args = parser.parse_args()
    p,b = [json.loads((folder/"plan.json").read_text()) for folder in (args.experiment,args.baseline)]
    if any(p[k] != b[k] for k in ("panels","pin","seed","attempts")):
        raise ValueError("unmatched reference")
    print(json.dumps([outcomes(args.experiment/str(i),args.baseline/str(i),rows)
                      for i,rows in enumerate(p["panels"])],indent=2))
