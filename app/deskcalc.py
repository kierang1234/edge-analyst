"""Exact arithmetic for the research desk (TradingAgents' calc tool, Apache-2.0 design, rewritten): the model writes an expression and
names its inputs, each a number or a reference to a recorded result ("e3:markets.US100.risk.last_close"), and this works the figure
out, so no agent does arithmetic in its head (house rule: code calculates every number).

Nothing is executed: the expression is parsed into Python's syntax tree and only numbers, the given names, + - * / ** %, unary minus,
lists, indexing and slicing (closes[-1], closes[-20:]) and a fixed set of functions are allowed."""
from __future__ import annotations

import ast
import math
import re
import statistics

MAX_EXPR = 600
MAX_LIST = 20000


class CalcError(ValueError):
    pass


def _num_list(x, fn):
    if not isinstance(x, list):
        raise CalcError(f"{fn} needs a series")
    vals = [v for v in x if isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v))]
    if not vals:
        raise CalcError(f"{fn}: the series has no numbers")
    return vals


def _std(x):
    v = _num_list(x, "std")
    return statistics.stdev(v) if len(v) > 1 else 0.0


FUNCS = {
    "abs": lambda x: abs(x), "sqrt": math.sqrt, "ln": math.log, "log": math.log10, "exp": math.exp,
    "round": lambda x, n=2: round(x, int(n)),
    "min": lambda *a: min(_num_list(a[0], "min")) if len(a) == 1 else min(a),
    "max": lambda *a: max(_num_list(a[0], "max")) if len(a) == 1 else max(a),
    "sum": lambda x: sum(_num_list(x, "sum")), "mean": lambda x: statistics.fmean(_num_list(x, "mean")),
    "median": lambda x: statistics.median(_num_list(x, "median")), "std": _std, "len": lambda x: len(x),
    "pct": lambda a, b: (b / a - 1) * 100,  # percent change from a to b
}
BINOPS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
          ast.Mod: lambda a, b: a % b, ast.Pow: lambda a, b: a ** b}


def _scalar(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise CalcError("arithmetic needs numbers (use a function such as mean() on a series)")
    return v


def evaluate(expr: str, names: dict):
    if not isinstance(expr, str) or not expr.strip() or len(expr) > MAX_EXPR:
        raise CalcError(f"give an expression of up to {MAX_EXPR} characters")
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as e:
        raise CalcError(f"can't read the expression: {e.msg}") from None

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.Name):
            if n.id not in names:
                raise CalcError(f"unknown name {n.id}: give it in values")
            return names[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = _scalar(ev(n.operand))
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp) and type(n.op) in BINOPS:
            a, b = _scalar(ev(n.left)), _scalar(ev(n.right))
            if isinstance(n.op, ast.Pow) and abs(b) > 100:
                raise CalcError("exponent too large")
            try:
                return BINOPS[type(n.op)](a, b)
            except ZeroDivisionError:
                raise CalcError("division by zero") from None
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and not n.keywords:
            try:
                return FUNCS[n.func.id](*[ev(a) for a in n.args])
            except CalcError:
                raise
            except (TypeError, ValueError, ZeroDivisionError, statistics.StatisticsError) as e:
                raise CalcError(f"{n.func.id}: {e}") from None
        if isinstance(n, (ast.List, ast.Tuple)):
            return [ev(x) for x in n.elts]
        if isinstance(n, ast.Subscript):
            seq = ev(n.value)
            if not isinstance(seq, list):
                raise CalcError("only a series can be indexed")
            s = n.slice
            if isinstance(s, ast.Slice):
                lo = None if s.lower is None else int(_scalar(ev(s.lower)))
                hi = None if s.upper is None else int(_scalar(ev(s.upper)))
                if s.step is not None:
                    raise CalcError("slices take no step")
                return seq[lo:hi]
            i = int(_scalar(ev(s)))
            try:
                return seq[i]
            except IndexError:
                raise CalcError(f"index {i} is outside the series ({len(seq)} values)") from None
        raise CalcError(f"not allowed in an expression: {type(n).__name__}")

    out = ev(tree)
    if isinstance(out, float) and (math.isnan(out) or math.isinf(out)):
        raise CalcError("the result is not a finite number")
    return round(out, 10) if isinstance(out, float) else out


REF = re.compile(r"^(e\d+)(?::(.+))?$")


def lookup(payload, path: str | None):
    """'markets.US100.risk.windows[0].return_pct' or 'bars[-1].c' inside a result's payload. A list of dicts followed by a key gives the
    column ('bars.c' = every bar's close)."""
    cur = payload
    if not path:
        return cur
    for part in re.findall(r"[^.\[\]]+|\[-?\d+\]", path):
        if part.startswith("["):
            if not isinstance(cur, list):
                raise CalcError(f"{part} needs a list")
            try:
                cur = cur[int(part[1:-1])]
            except IndexError:
                raise CalcError(f"{part} is outside the list") from None
        elif isinstance(cur, dict):
            if part not in cur:
                raise CalcError(f"no field {part!r} (fields: {', '.join(list(cur)[:12])})")
            cur = cur[part]
        elif isinstance(cur, list) and cur and all(isinstance(x, dict) for x in cur):
            cur = [x.get(part) for x in cur]
        else:
            raise CalcError(f"can't read {part!r} here")
    return cur


def resolve(values: dict, get) -> tuple[dict, list]:
    """values: {name: number | 'e3:path'}; get(id) -> a recorded result. Returns (names, the ids used)."""
    names, used = {}, []
    for k, v in (values or {}).items():
        if not re.fullmatch(r"[A-Za-z_]\w{0,30}", str(k)) or k in FUNCS:
            raise CalcError(f"bad name {k!r}")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            names[k] = v
            continue
        m = REF.match(str(v).strip())
        if not m:
            raise CalcError(f"{k}: give a number or a reference such as e3:markets.US100.risk.last_close")
        rec = get(m.group(1))
        if not rec:
            raise CalcError(f"{k}: no recorded result {m.group(1)}")
        val = lookup(rec["payload"], m.group(2))
        if isinstance(val, list):
            if len(val) > MAX_LIST:
                raise CalcError(f"{k}: series too long")
        elif not isinstance(val, (int, float)) or isinstance(val, bool):
            raise CalcError(f"{k}: {v} is not a number or a series of numbers")
        names[k] = val
        used.append(m.group(1))
    return names, used
