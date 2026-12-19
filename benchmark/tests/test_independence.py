import ast
from pathlib import Path

from kxbench import generator as gen

GEN = Path(gen.__file__)


def test_generator_never_imports_detector():
    tree = ast.parse(GEN.read_text())
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not any(m.split(".")[0] == "kausalyx" for m in mods), mods


def test_runs_are_reproducible_and_splits_disjoint():
    assert gen.build_run("dev", 3).digest() == gen.build_run("dev", 3).digest()
    assert not set(gen.SPLIT_SEEDS["dev"]) & set(gen.SPLIT_SEEDS["heldout"])
    dev_fams = {f for fs in gen.families_for("dev").values() for f in fs}
    assert all(gen.FAMILIES[f]["split"] == "dev" for f in dev_fams)


def test_truth_never_leaks_into_stream():
    run = gen.build_run("dev", 1)
    blob = str([r for _, r in run.events]) + str(run.warmup)
    for key in ("attack", "malicious", run.family):
        assert key not in blob
