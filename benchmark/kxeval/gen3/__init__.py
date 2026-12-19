"""Frozen generator for dataset kxeval-3 (benchmark v3).

These three modules are byte-for-byte copies of kxeval/{world,scenarios,events}.py at PR #2 head
e27c264, kept so that kxeval-3 (and its consumed test split) stays reproducible after the v1
generator changes. Never edit them: `generator_code_hash` in the kxeval-3 manifests covers them.
INDEPENDENCE RULE: standard library only; never imports `kausalyx`.
"""
