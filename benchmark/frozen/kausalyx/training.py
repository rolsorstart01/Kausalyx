"""Train the behavioural baseline on labelled synthetic telemetry.

Data splits (all simulated, generated deterministically from seeds):
  train       normal fleet telemetry, seeds 0-2 (2 h each)
  calibration normal fleet telemetry, seed 10 (held out, turns raw scores into percentiles)
  validation  scenario runs, seeds 500-509 (used once to pick the anomaly threshold)
  test        scenario runs, seeds 1000+ (never used for fitting or tuning; see evaluation.py)

Usage: python -m kausalyx.training [--out PATH]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterable

from . import simulator as sim
from .anomaly import Baseline
from .normalize import Normaliser
from .schema import Event

TRAIN_SEEDS = (0, 1, 2)
CAL_SEED = 10
VAL_SEEDS = range(500, 510)
DEFAULT_PATH = Path(__file__).parent / "data" / "baseline.json"


def to_events(raws: Iterable[dict[str, Any]]) -> list[Event]:
    n = Normaliser(allow_replay=True)
    out = []
    for r in raws:
        res = n.normalise(r, simulated=True)
        if res.event is not None:
            out.append(res.event)
    return out


def _labelled_scores(b: Baseline, seeds: Iterable[int]) -> list[tuple[float, bool]]:
    rows: list[tuple[float, bool]] = []
    for name in sim.SCENARIOS:
        for seed in seeds:
            run = sim.build(name, seed)
            scorer = b.score_stream()
            for e in to_events(run.raw):
                rows.append((scorer.score(e), e.event_id in run.malicious_ids))
    return rows


def _f1_at(rows: list[tuple[float, bool]], thr: float) -> tuple[float, float, float]:
    tp = sum(1 for s, y in rows if s >= thr and y)
    fp = sum(1 for s, y in rows if s >= thr and not y)
    fn = sum(1 for s, y in rows if s < thr and y)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def train(out: Path = DEFAULT_PATH) -> dict[str, Any]:
    train_events = to_events(r for s in TRAIN_SEEDS for r in sim.training_corpus(s))
    cal_events = to_events(sim.training_corpus(CAL_SEED))
    b = Baseline().fit(train_events).calibrate(cal_events)
    val = _labelled_scores(b, VAL_SEEDS)
    candidates = [0.95, 0.98, 0.99, 0.995, 0.999, 1.0]
    table = {t: _f1_at(val, t) for t in candidates}
    best = max(candidates, key=lambda t: (table[t][2], t))
    b.threshold = best
    b.save(out)
    report = {
        "train_events": len(train_events), "calibration_events": len(cal_events),
        "validation_events": len(val), "validation_positive": sum(1 for _, y in val if y),
        "threshold_selected": best,
        "validation_table": {str(t): {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4)}
                             for t, (p, r, f) in table.items()},
        "vocabulary": len(b.unigram_global), "roles": sorted(b.unigram_role),
    }
    (out.parent / "training_report.json").write_text(json.dumps(report, indent=2))
    return report


def load_or_train(path: Path = DEFAULT_PATH) -> Baseline:
    if not path.exists():
        train(path)
    return Baseline.load(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=DEFAULT_PATH)
    print(json.dumps(train(ap.parse_args().out), indent=2))
