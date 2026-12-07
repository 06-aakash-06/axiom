"""Constrained, typed arithmetic with bounded rounding intervals."""
from dataclasses import dataclass
import math

from src.discovery.fixtures import Case, LAGS


class Inapplicable(ValueError):
    pass


@dataclass(frozen=True)
class Interval:
    low: float
    high: float

    @classmethod
    def around(cls, number, half=0):
        return cls(number-half, number+half)

    @property
    def center(self):
        return (self.low + self.high) / 2


BINARY = {"add", "subtract", "multiply", "divide", "pct_change"}
REDUCE = {"sum", "mean", "min", "max", "weighted_sum", "weighted_mean"}
GUARDS = {"current_series", "matched_dimensions", "closed_partition", "same_release"}
FIELDS = {"x": "scalar", "child_x": "vector", "child_w": "vector"}


@dataclass(frozen=True)
class Expr:
    op: str
    args: tuple["Expr", ...] = ()
    parameter: str | int | float | None = None

    def export(self):
        return {"op": self.op, **({"args": [a.export() for a in self.args]} if self.args else {}),
                **({"parameter": self.parameter} if self.parameter is not None else {})}


def parse(expr, depth=0):
    if (depth > 9 or not isinstance(expr, dict) or set(expr) - {"op", "args", "parameter"}
            or not isinstance(expr.get("op"), str)
            or not isinstance(expr.get("args", []), list) or len(expr.get("args", [])) > 2):
        raise ValueError("Invalid expression node")
    result = Expr(expr["op"], tuple(parse(a, depth+1) for a in expr.get("args", [])), expr.get("parameter"))
    infer(result)
    return result


def infer(e):
    args = tuple(infer(a) for a in e.args)
    if e.op == "field" and not args and isinstance(e.parameter, str) and e.parameter in FIELDS:
        return FIELDS[e.parameter]
    if e.op == "lag" and not args and type(e.parameter) is int and e.parameter in LAGS:
        return "scalar"
    if (e.op == "constant" and not args and type(e.parameter) in (int, float)
            and math.isfinite(e.parameter) and abs(e.parameter) <= 1000):
        return "scalar"
    if e.op == "when" and args in (("scalar",), ("boolean",)) and isinstance(e.parameter, str) and e.parameter in GUARDS:
        return args[0]
    if e.parameter is None:
        if e.op in BINARY and len(args) == 2 and args[0] == args[1] and args[0] in ("scalar", "vector"):
            return args[0]
        if e.op == "overlaps" and args == ("scalar", "scalar"):
            return "boolean"
        if e.op in REDUCE:
            required = ("vector", "vector") if e.op.startswith("weighted_") else ("vector",)
            if args == required:
                return "scalar"
    raise ValueError(f"Unsupported expression shape: {e.op}/{args}/{e.parameter}")


def arithmetic(op, a, b):
    if op == "add":
        return Interval(a.low+b.low, a.high+b.high)
    if op == "subtract":
        return Interval(a.low-b.high, a.high-b.low)
    if op == "multiply":
        values = (a.low*b.low, a.low*b.high, a.high*b.low, a.high*b.high)
        return Interval(min(values), max(values))
    if b.low <= 0 <= b.high:
        raise Inapplicable("denominator_contains_zero")
    values = (a.low/b.low, a.low/b.high, a.high/b.low, a.high/b.high)
    result = Interval(min(values), max(values))
    if op == "pct_change":
        return Interval((result.low-1)*100, (result.high-1)*100)
    if op == "divide":
        return result
    raise ValueError(op)


def meets(case, guard):
    if guard == "current_series":
        return case.source.get("series") == "Current"
    if guard == "matched_dimensions":
        return case.source.get("matched_dimensions", False) is True
    if guard == "same_release":
        return case.source.get("same_release", False) is True
    if guard == "closed_partition":
        if "parent_weight" not in case.source:
            return False
        child_ids = case.source.get("children", ())
        return (bool(case.children) and len(child_ids) == len(case.children) == len(set(child_ids))
                and all(w > 0 for _, w in case.children)
                and abs(sum(w for _, w in case.children)-float(case.source["parent_weight"])) <= 1e-9)
    raise ValueError(guard)


def execute(e, case: Case, *, rounding=True):
    half = case.input_half if rounding else 0

    def evaluate(node):
        op, p = node.op, node.parameter
        if op == "field":
            if p == "x":
                if case.x is None:
                    raise Inapplicable("missing_input")
                return Interval.around(case.x, half)
            if not case.children:
                raise Inapplicable("missing_partition")
            return tuple(Interval.around(x, half) if p == "child_x" else Interval.around(w)
                         for x, w in case.children)
        if op == "lag":
            if p not in case.history:
                raise Inapplicable(f"missing_lag_{p}")
            return Interval.around(case.history[p], half)
        if op == "constant":
            return Interval.around(p)
        if op == "when":
            if not meets(case, p):
                raise Inapplicable(p)
            return evaluate(node.args[0])
        inputs = tuple(evaluate(arg) for arg in node.args)
        if op in BINARY:
            a, b = inputs
            if isinstance(a, tuple):
                return tuple(arithmetic(op, i, j) for i, j in zip(a, b, strict=True))
            return arithmetic(op, a, b)
        if op == "overlaps":
            a, b = inputs
            return a.low <= b.high and b.low <= a.high
        values = inputs[0]
        if op in ("min", "max"):
            fn = min if op == "min" else max
            return Interval(fn(v.low for v in values), fn(v.high for v in values))
        divisor = len(values) if op == "mean" else 1
        if op.startswith("weighted_"):
            weights = inputs[1]
            if any(w.low <= 0 or w.low != w.high for w in weights):
                raise Inapplicable("weight_must_be_positive_and_fixed")
            values = tuple(arithmetic("multiply", v, w) for v, w in zip(values, weights, strict=True))
            if op == "weighted_mean":
                divisor = sum(w.low for w in weights)
        return Interval(sum(v.low for v in values)/divisor, sum(v.high for v in values)/divisor)

    return evaluate(e)
