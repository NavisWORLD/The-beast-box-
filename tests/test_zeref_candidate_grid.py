import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "scripts" / "zeref_training_recipe.py"


def specs():
    tree = ast.parse(SRC.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "CAND_SPECS":
            return ast.literal_eval(node.value)
    raise AssertionError("CAND_SPECS not found")


def test_candidate_grid_explores_below_base_lr():
    # Run 50448794607: best candidate was the lowest lr and still regressed.
    # The grid must include gentler variants, not only hotter ones.
    s = specs()
    assert all(len(x) == 7 for x in s)
    assert min(x[0] for x in s) <= 0.25
    assert sum(1 for x in s if x[0] < 0.6) >= 2


def test_candidate_grid_varies_anchor_strength():
    s = specs()
    assert max(x[2] for x in s) >= 2.0
    assert any(x[2] == 1.0 for x in s)


def test_first_four_candidates_include_gentle_variants():
    # Workflow runs 4 candidates; gentle ones must be inside that window.
    s = specs()[:4]
    assert min(x[0] for x in s) <= 0.25
    assert max(x[2] for x in s) >= 2.0


def test_candidate_grid_varies_mix_and_fresh_weight():
    s = specs()[:4]
    assert any(x[3] >= 14 and x[4] == 0 for x in s)
    assert max(x[6] for x in s) >= 8.0
    assert min(x[5] for x in s) <= 16
