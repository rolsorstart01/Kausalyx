"""Print how the detector saw each attack event of a run: python -m kxbench.diagnose heldout-100152"""
import sys
from . import generator as gen, harness as h
from kausalyx.pipeline import Pipeline
from kausalyx.correlation import EngineConfig
from kausalyx.policy import SandboxPolicy

for rid in sys.argv[1:]:
    split, seed = rid.rsplit('-',1)
    run = gen.build_run(split, int(seed)); t=run.truth; atk=set(t['attack_event_ids'])
    p = Pipeline(h.fleet_baseline(run.warmup), EngineConfig(), {x['sandbox_id']: SandboxPolicy.from_dict(x) for x in run.policies}, allow_replay=True)
    for _, raw in run.events: p.ingest_raw(raw, simulated=True)
    eng=p.engine
    print('==',rid,run.family,run.condition,'agents',t['attack_agents'])
    for i in sorted(atk-set(t['attack_dropped']), key=lambda i:t['true_ts'][i]):
        se=eng.events.get(i)
        if not se: print('  (not ingested)',i); continue
        c=eng.cluster_of(i)
        print(f"  {se.event.agent_id[:14]:14} {se.event.event_type:14} {se.event.resource[:40]:40} stage={se.stage} notable={se.notable} anom={se.anomaly:.3f} novel={se.novel}",
              '| cl', (c.id[-6:], c.classification, c.score, c.stages, len(c.agents)) if c else None)
