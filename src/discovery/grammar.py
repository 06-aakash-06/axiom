"""Bounded hypotheses shared by all search methods and model proposals."""
from dataclasses import dataclass

from src.discovery.expressions import Expr, infer
from src.discovery.fixtures import LAGS


@dataclass(frozen=True)
class Candidate:
    id: str
    expr: Expr
    tier: int
    complexity: int


def make(mode, lag=None, scale=None):
    if not isinstance(mode, str):
        raise ValueError("Mode must be an enumerated string")
    if lag is not None or scale is not None:
        if type(lag) is not int or lag not in LAGS or type(scale) is not int or scale not in (1, 50, 100, 200):
            raise ValueError("Unsupported lag or scale")
        x, z = Expr("field", parameter="x"), Expr("lag", parameter=lag)
        delta = Expr("subtract", (x, z))
        denominators = {"relative": z, "current_denominator": x, "symmetric": Expr("add", (x, z))}
        if mode not in ("difference", *denominators):
            raise ValueError("Unknown temporal mode")
        body = delta if mode == "difference" else Expr("divide", (delta, denominators[mode]))
        e = (Expr("pct_change", (x, z)) if mode == "relative" and scale == 100 else
             body if scale == 1 else Expr("multiply", (Expr("constant", parameter=scale), body)))
        tier = 0 if lag in (1, 3) and mode in ("difference", "relative") else (
            2 if mode in ("current_denominator", "symmetric") else 1)
        name = f"{mode}:{lag}:{scale}"
    else:
        x, w = Expr("field", parameter="child_x"), Expr("field", parameter="child_w")
        if mode in ("sum", "mean", "min", "max"):
            tier, e = 0, Expr(mode, (x,))
        elif mode in ("weighted_sum", "weighted_mean"):
            tier, e = 1, Expr(mode, (x, w))
        elif mode == "weighted_square":
            tier, e = 2, Expr("weighted_mean", (x, Expr("multiply", (w, w))))
        else:
            raise ValueError("Unknown aggregation mode")
        name = mode
    infer(e)
    return Candidate(name, e, tier, node_count(e))


def node_count(e):
    return 1 + sum(node_count(arg) for arg in e.args)


def generate(task):
    if task.endswith("hierarchy"):
        return tuple(make(m) for m in ("sum", "mean", "min", "max", "weighted_sum", "weighted_mean", "weighted_square"))
    return tuple(make(mode, lag, scale)
                 for lag in LAGS
                 for mode in ("difference", "relative", "current_denominator", "symmetric")
                 for scale in ((1,) if mode == "difference" else (1, 50, 100, 200)))
