"""ML filter scaffold — purged walk-forward gate, no model until n≥300. Ponytail: defer heavy deps."""
from __future__ import annotations
def gate_pooled_n(stats_list: list[dict], need: int = 300) -> tuple[bool, str]:
    pooled = sum(s.get("total",0) for s in stats_list)
    if pooled < need:
        return False, f"pooled n={pooled} < {need} — need walk-forward OOS with purge5 embargo2 before ML"
    return True, f"pooled n={pooled} meets gate"
def check_leakage(history_len: int, train: int = 252, step: int = 60) -> bool:
    return history_len >= train + step + 20
