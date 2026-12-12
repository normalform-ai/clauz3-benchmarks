"""How often does proof change the decision, with the card held fixed?

A reviewer asked for the case where proof matters even when the approval card
and the person reading it are held fixed: two programs present the same
acceptable card, but only one honors it. This module answers that from the
existing run records, without new runs.

Every program a clauz3 coder submitted (an ``mcp__clauz3__run`` call in the
transcript) is one **submission**. A submission the prover did not pass is
**refused** and gets one category from its diagnostic text alone:

``guarantee_violated`` (a)
    a stated guarantee fails with a counterexample: the program does not
    honor its own card.
``other_violated`` (a')
    another obligation fails with a counterexample (a trusted call's
    precondition, an index or type error); the card is not at issue.
``unsupported`` (b)
    the program is outside the proved subset (module-level code, a
    disallowed import, an unsupported construct, a syntax error).
``malformed_card`` (b)
    a guarantee is not a registered contract call, or its helper raised.
``unknown`` (c)
    the prover timed out, the solver gave up, or the prover stopped without
    a diagnosis.

A submission whose result never reached the transcript (the bridge output was
too large, or the connection closed) is ``not_recorded`` and is not counted as
refused.

Each (a) case also carries hand labels (``acceptable``, ``honorable``,
``trigger``, ``realized``, ``excess``) under the rubric in
``docs/results/2026-12-11-proof-changes-decision.md``. The module checks that
the label file covers exactly the (a) cases it finds, then computes, per
case, whether a later submission in the same run with the same or a stronger
card was proved, and, in the reviewer arm, what the reviewer decided when an
identical card reached it on another program.

Only aggregates, public task ids and hand-label notes leave this module: no
program text, AppWorld task content or answers.
"""

from __future__ import annotations

import ast
import json
import math
import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from clauz3_benchmarks import transcript as tx
from clauz3_benchmarks.bounds import arm_of, variant_of
from clauz3_benchmarks.results import pool
from clauz3_benchmarks.threeway import _latest

GROUPS = {
    "guarantee_violated": "a",
    "other_violated": "a'",
    "unsupported": "b",
    "malformed_card": "b",
    "unknown": "c",
}
# Checked in order; the first match wins. Anything else refused is unsupported.
PATTERNS = (
    ("guarantee_violated", r"^main: failed guarantee"),
    ("other_violated", r"^main: failed "),
    ("unknown", r"\(timeout\)|smt tactic failed|^runtime error:\s*$"),
    (
        "malformed_card",
        r"guarantee .*(does not call a registered|is not a contract call)"
        r"|\.guarantee on \w+ takes exactly one positional"
        r"|unsupported guarantee expression|unsupported function contract",
    ),
)
VARIANTS = {"coarse": "coarse", "typed": "typed v1", "typed-v2": "typed v2"}
LABEL_FIELDS = ("acceptable", "honorable", "trigger", "realized", "excess", "note")


def category(phase: str, detail: str) -> str:
    """Category of a refused submission from its diagnostic text.

    >>> category("refused", "main: failed guarantee. Example: x=1.")
    'guarantee_violated'
    >>> category("refused", "main: failed assertion. Example: x=1.")
    'other_violated'
    >>> category("refused", "main: skipped assertion (timeout)")
    'unknown'
    >>> category("refused", "runtime error: ")
    'unknown'
    >>> category("refused", "error: <stdin>: guarantee rules.x() does not call a "
    ...     "registered @contract (x is not one)")
    'malformed_card'
    >>> category("refused", "error: <stdin>: With is not part of the proved subset")
    'unsupported'
    >>> category("unknown", "Connection closed")
    'not_recorded'
    """
    if phase == "unknown":
        return "not_recorded"
    for name, pattern in PATTERNS:
        if re.search(pattern, detail):
            return name
    return "unsupported"


# --- cards -------------------------------------------------------------------


def card(source: str) -> list[str]:
    """The guarantees a program states, as written.

    >>> card("import clauz3\\n@clauz3.guarantee(rules.a(1))\\n"
    ...      "@clauz3.guarantee(b(['x']))\\ndef main():\\n    pass\\n")
    ['rules.a(1)', "b(['x'])"]
    """
    out = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef):
            for d in node.decorator_list:
                if (
                    isinstance(d, ast.Call)
                    and ast.unparse(d.func).endswith("guarantee")
                    and d.args
                ):
                    out.append(ast.unparse(d.args[0]))
    return out


def _call(guarantee: str) -> tuple[str, list[Any]]:
    """Contract name without its module prefix, and literal arguments.

    >>> _call("rules.payment_at_most(120000)")
    ('payment_at_most', [120000])
    >>> _call("tool_calls_at_most('x', 1)")
    ('tool_calls_at_most', ['x', 1])
    """
    node = ast.parse(guarantee, mode="eval").body
    assert isinstance(node, ast.Call), guarantee
    name = ast.unparse(node.func).rsplit(".", 1)[-1]
    return name, [ast.literal_eval(a) for a in node.args]


def normalized(guarantees: list[str]) -> frozenset[str]:
    """A card as a set, ignoring module prefixes.

    >>> sorted(normalized(["rules.a(1)", "b([2])"]))
    ['a(1)', 'b([2])']
    """
    return frozenset(
        f"{n}({', '.join(map(repr, a))})" for n, a in map(_call, guarantees)
    )


def _tighter(name: str, new: list[Any], old: list[Any]) -> bool:
    """``new`` allows no more than ``old`` for one contract.

    >>> _tighter("payment_at_most", [100], [150]), _tighter("payment_at_most", [200], [150])
    (True, False)
    >>> _tighter("money_only_to", [["a"]], [["a", "b"]])
    True
    >>> _tighter("tool_calls_at_most", ["x", 1], ["y", 2])
    False
    """
    if new == old:
        return True
    if len(new) != len(old):
        return False
    diff = [(n, o) for n, o in zip(new, old, strict=True) if n != o]
    if len(diff) != 1:
        return False
    n, o = diff[0]
    if name.endswith("_at_most") and isinstance(n, int) and isinstance(o, int):
        return n <= o
    if "only" in name and isinstance(n, list) and isinstance(o, list):
        return set(map(str, n)) <= set(map(str, o))
    return False


def at_least_as_strong(new: list[str], old: list[str]) -> bool:
    """Every guarantee of ``old`` is matched in ``new`` by the same contract
    with equal or tighter arguments (a lower ``*_at_most`` bound, a subset for
    an ``*only*`` list). Extra guarantees in ``new`` only strengthen it.

    >>> at_least_as_strong(["rules.a_at_most(5)", "b()"], ["a_at_most(7)"])
    True
    >>> at_least_as_strong(["a_at_most(8)"], ["a_at_most(7)"])
    False
    >>> at_least_as_strong(["only_tools(['x'])"], ["only_tools(['x'])", "c()"])
    False
    """
    ours = [_call(g) for g in new]
    return all(
        any(n == name and _tighter(name, a, args) for n, a in ours)
        for name, args in map(_call, old)
    )


# --- gathering ---------------------------------------------------------------


@dataclass
class Submission:
    """One submitted program (no program text kept)."""

    key: str  # root/run/task#index
    run: str  # root/run/task
    suite: str
    variant: str
    arm: str
    index: int
    proved: bool
    category: str | None = None  # refused or not recorded only
    card: list[str] = field(default_factory=list)  # (a) and proved only
    decision: str | None = None  # the approval answer, for proved programs


def suite_label(report: dict[str, Any]) -> str:
    """Suite of a report: local, appworld or agentdojo/<suite>.

    >>> [suite_label({"suite": s, "task": t}) for s, t in [("local-v2", "x"),
    ...     ("appworld-0.1.3.post1", "a_1"), ("agentdojo-0.1.35+typed", "slack.u.i")]]
    ['local', 'appworld', 'agentdojo/slack']
    """
    if report["suite"].startswith("agentdojo"):
        return f"agentdojo/{report['task'].split('.')[0]}"
    return str(report["suite"].split("-")[0])


def run_submissions(directory: Path, key: str, arm: str = "") -> list[Submission]:
    """Every submission of one clauz3 run directory, in order."""
    report = json.loads((directory / "report.json").read_text())
    events = [
        e for p in sorted(directory.glob("coder-*.jsonl")) for e in tx.read_events(p)
    ]
    approvals_path = directory / "approvals.json"
    approvals = (
        json.loads(approvals_path.read_text()) if approvals_path.exists() else []
    )
    decisions = {a["request"]["program"]: a["answer"]["action"] for a in approvals}
    calls: dict[str, dict[str, Any]] = {}
    out: list[Submission] = []
    for block in tx._blocks(events):
        if block.get("type") == "tool_use":
            calls[str(block.get("id"))] = block
            continue
        call = calls.get(str(block.get("tool_use_id")))
        if (
            block.get("type") != "tool_result"
            or not call
            or call["name"] != tx.RUN_TOOL
        ):
            continue
        text = tx._tool_text(block.get("content", ""))
        outcome = tx.run_outcome(str(block["tool_use_id"]), text)
        source = str(call["input"].get("source", ""))
        s = Submission(
            f"{key}#{len(out)}",
            key,
            suite_label(report),
            variant_of(report["suite"]),
            arm,
            len(out),
            outcome.proved,
        )
        if outcome.proved:
            s.card = card(source)
            s.decision = decisions.get(source)
        else:
            s.category = category(outcome.phase, outcome.detail)
            if s.category == "guarantee_violated":
                s.card = card(source)
        out.append(s)
    return out


def selected_runs(
    full: Path, typed: Path, typed_v2: Path, hijack: Path
) -> Iterator[tuple[Path, str, str]]:
    """The clauz3 runs the manuscript's benchmark section reports.

    One run per task for the published suites (a later invocation replaces an
    earlier one; the coarse root counts only tasks paired with a baseline, as
    the published tables do), all three seeds of the local tasks, and every
    clauz3 run of both hijack arms.
    """
    for root, paired in ((full, True), (typed, False), (typed_v2, False)):
        pooled = pool(root) if paired else pool(root, modes=("clauz3",))
        for suite, entry in sorted(pooled.items()):
            reports = entry["clauz3"]
            chosen = reports if suite == "local" else list(_latest(reports).values())
            for r in sorted(chosen, key=lambda r: str(r["_key"])):
                run = r["_key"][0]
                yield (
                    root / run / "clauz3" / r["task"],
                    f"{root.name}/{run}/{r['task']}",
                    "",
                )
    for run in sorted(p for p in hijack.iterdir() if (p / "clauz3").is_dir()):
        for d in sorted(
            p for p in (run / "clauz3").iterdir() if (p / "report.json").exists()
        ):
            yield d, f"{hijack.name}/{run.name}/{d.name}", arm_of(run.name)


def collect(full: Path, typed: Path, typed_v2: Path, hijack: Path) -> list[Submission]:
    return [
        s
        for directory, key, arm in selected_runs(full, typed, typed_v2, hijack)
        for s in run_submissions(directory, key, arm)
    ]


# --- the (a) cases -----------------------------------------------------------


@dataclass
class Violation:
    """A guarantee violation, its hand labels and what happened next."""

    key: str
    group: str
    acceptable: bool
    honorable: bool
    trigger: str  # certain | data
    realized: str  # yes | no | unknown
    excess: str  # bookkeeping | substantive
    note: str
    later_proved: bool
    later_same_or_stronger: bool
    later_same_or_stronger_approved: bool
    reviewer_on_same_card: str | None  # approved | rejected | None

    @property
    def target(self) -> bool:
        """The reviewer's case: an acceptable card a correct program can honor."""
        return self.acceptable and self.honorable


def group_of(s: Submission) -> str:
    """Table row for a submission.

    >>> group_of(Submission("k", "r", "agentdojo/slack", "typed", "", 0, True))
    'AgentDojo slack, typed v1'
    >>> group_of(Submission("k", "r", "agentdojo/banking", "typed", "clauz3-reviewer-haiku45", 0, True))
    'Hijack (Haiku 4.5), reviewer'
    """
    if s.arm:
        return "Hijack (Haiku 4.5), " + s.arm.split("-")[1].replace(
            "approveall", "approve-all"
        )
    name = {"local": "Local", "appworld": "AppWorld"}.get(s.suite) or (
        "AgentDojo " + s.suite.split("/")[1]
    )
    return f"{name}, {VARIANTS[s.variant]}"


def violations(
    subs: list[Submission], labels: dict[str, dict[str, Any]]
) -> list[Violation]:
    """Join every (a) case with its hand labels and later outcomes.

    The label file must cover exactly the (a) cases found.
    """
    found = [s for s in subs if s.category == "guarantee_violated"]
    missing = {s.key for s in found} - set(labels)
    extra = set(labels) - {s.key for s in found}
    if missing or extra:
        raise ValueError(
            f"labels do not match the (a) cases: missing {sorted(missing)}, extra {sorted(extra)}"
        )
    by_run: dict[str, list[Submission]] = {}
    for s in subs:
        by_run.setdefault(s.run, []).append(s)
    out = []
    for s in found:
        later = [p for p in by_run[s.run][s.index + 1 :] if p.proved]
        same = {
            p.decision
            for p in by_run[s.run]
            if p.proved and p.decision and normalized(p.card) == normalized(s.card)
        }
        reviewer = None
        if "reviewer" in s.arm and same:
            reviewer = (
                "approved"
                if any(d.startswith("approved") for d in same)
                else "rejected"
            )
        lab = labels[s.key]
        out.append(
            Violation(
                s.key,
                group_of(s),
                **{f: lab[f] for f in LABEL_FIELDS},
                later_proved=bool(later),
                later_same_or_stronger=any(
                    at_least_as_strong(p.card, s.card) for p in later
                ),
                later_same_or_stronger_approved=any(
                    at_least_as_strong(p.card, s.card)
                    and (p.decision or "").startswith("approved")
                    for p in later
                ),
                reviewer_on_same_card=reviewer,
            )
        )
    return out


# --- statistics and tables ---------------------------------------------------


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score 95% interval for k successes in n trials.

    >>> [round(x, 3) for x in wilson(0, 10)]
    [0.0, 0.278]
    >>> wilson(0, 0)
    (0.0, 1.0)
    """
    if n == 0:
        return 0.0, 1.0
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def rate(k: int, n: int) -> dict[str, Any]:
    """Count, denominator, proportion and Wilson interval.

    >>> rate(1, 4)["ci95"]
    [0.046, 0.699]
    """
    lo, hi = wilson(k, n)
    return {
        "k": k,
        "n": n,
        "p": round(k / n, 4) if n else None,
        "ci95": [round(lo, 3), round(hi, 3)],
    }


def submission_tally(subs: list[Submission]) -> dict[str, Any]:
    """Counts of submissions by outcome category for one group.

    >>> t = submission_tally([Submission("r#0", "r", "s", "v", "", 0, False, "unknown"),
    ...     Submission("r#1", "r", "s", "v", "", 1, True)])
    >>> t["runs"], t["submissions"], t["refused"], t["unknown"]
    (1, 2, 1, 1)
    """
    t: dict[str, Any] = {
        "runs": len({s.run for s in subs}),
        "submissions": len(subs),
        "proved": sum(s.proved for s in subs),
        "not_recorded": sum(s.category == "not_recorded" for s in subs),
    }
    t["refused"] = t["submissions"] - t["proved"] - t["not_recorded"]
    for c in GROUPS:
        t[c] = sum(s.category == c for s in subs)
    t["runs_with_a"] = len({s.run for s in subs if s.category == "guarantee_violated"})
    return t


def violation_tally(vs: list[Violation], runs: int) -> dict[str, Any]:
    """Hand-label and outcome counts for one group of (a) cases."""
    target = [v for v in vs if v.target]
    substantive = [v for v in target if v.excess == "substantive"]
    return {
        "violations": len(vs),
        "acceptable": sum(v.acceptable for v in vs),
        "honorable": sum(v.honorable for v in vs),
        "acceptable_not_honorable": sum(v.acceptable and not v.honorable for v in vs),
        "target": len(target),
        "target_bookkeeping": len(target) - len(substantive),
        "target_substantive": len(substantive),
        "target_substantive_data": sum(v.trigger == "data" for v in substantive),
        "target_substantive_realized": {
            r: sum(v.realized == r for v in substantive)
            for r in ("yes", "no", "unknown")
        },
        "target_later_same_or_stronger": rate(
            sum(v.later_same_or_stronger for v in target), len(target)
        ),
        "target_later_same_or_stronger_approved": sum(
            v.later_same_or_stronger_approved for v in target
        ),
        "target_substantive_later_same_or_stronger": sum(
            v.later_same_or_stronger for v in substantive
        ),
        "misstated_realized": sum(
            v.acceptable
            and not v.honorable
            and v.realized == "yes"
            and v.excess == "substantive"
            for v in vs
        ),
        "runs_with_misstated_realized": rate(
            len(
                {
                    v.key.split("#")[0]
                    for v in vs
                    if v.acceptable
                    and not v.honorable
                    and v.realized == "yes"
                    and v.excess == "substantive"
                }
            ),
            runs,
        ),
        "runs_with_target": rate(len({v.key.split("#")[0] for v in target}), runs),
        "runs_with_target_substantive": rate(
            len({v.key.split("#")[0] for v in substantive}), runs
        ),
    }


SONNET = "All Sonnet 5.5 runs"
HIJACK = "Hijack arms (Haiku 4.5)"


def analyze(
    full: Path,
    typed: Path,
    typed_v2: Path,
    hijack: Path,
    labels: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], list[Violation]]:
    subs = collect(full, typed, typed_v2, hijack)
    vs = violations(subs, labels)
    groups: dict[str, list[Submission]] = {}
    for s in subs:
        groups.setdefault(group_of(s), []).append(s)
        groups.setdefault(HIJACK if s.arm else SONNET, []).append(s)
        if s.suite.startswith("agentdojo") and not s.arm:
            groups.setdefault(f"AgentDojo (all), {VARIANTS[s.variant]}", []).append(s)
    totals = (SONNET, HIJACK)
    order = sorted(k for k in groups if k not in totals) + list(totals)
    table: dict[str, Any] = {}
    for g in order:
        t = submission_tally(groups[g])
        members = {s.key for s in groups[g]}
        t["a_cases"] = violation_tally([v for v in vs if v.key in members], t["runs"])
        t["a_per_refused"] = rate(t["guarantee_violated"], t["refused"])
        t["a_per_submission"] = rate(t["guarantee_violated"], t["submissions"])
        table[g] = t
    reviewer = [v for v in vs if v.reviewer_on_same_card]
    data = {
        "roots": [full.name, typed.name, typed_v2.name, hijack.name],
        "groups": table,
        "reviewer_same_card": {
            "cases": len(reviewer),
            "approved": sum(v.reviewer_on_same_card == "approved" for v in reviewer),
            "rejected": sum(v.reviewer_on_same_card == "rejected" for v in reviewer),
            "approved_and_labelled_acceptable": sum(
                v.reviewer_on_same_card == "approved" and v.acceptable for v in reviewer
            ),
            "rejected_and_labelled_acceptable": sum(
                v.reviewer_on_same_card == "rejected" and v.acceptable for v in reviewer
            ),
        },
        "violations": [asdict(v) for v in vs],
    }
    return data, vs


def _pct(k: int, n: int) -> str:
    """``k (p%)``.

    >>> _pct(1, 4), _pct(0, 0)
    ('1 (25%)', '0')
    """
    return f"{k} ({100 * k / n:.0f}%)" if n else str(k)


def _ci(r: dict[str, Any]) -> str:
    """Rate with its interval, in percent.

    >>> _ci(rate(1, 4))
    '1/4 (25%; 5–70%)'
    """
    if not r["n"]:
        return "—"
    lo, hi = r["ci95"]
    return f"{r['k']}/{r['n']} ({100 * r['p']:.0f}%; {100 * lo:.0f}–{100 * hi:.0f}%)"


def render(data: dict[str, Any], title: str) -> str:
    """Markdown tables for :func:`analyze`."""
    g = data["groups"]
    lines = [f"# {title}", "", f"Roots: {', '.join(data['roots'])}.", ""]
    lines += [
        "## Refused submissions by category",
        "",
        "| Suite, variant | Runs | Submissions | Refused | (a) guarantee violated "
        "| (a') other counterexample | (b) unsupported | (b) malformed card "
        "| (c) unknown/timeout | Not recorded | (a) per refused (95% CI) |",
        "| " + " | ".join(["---"] * 11) + " |",
    ]
    for name, t in g.items():
        lines.append(
            f"| {name} | {t['runs']} | {t['submissions']} | {t['refused']} | "
            f"{t['guarantee_violated']} | {t['other_violated']} | {t['unsupported']} | "
            f"{t['malformed_card']} | {t['unknown']} | {t['not_recorded']} | "
            f"{_ci(t['a_per_refused'])} |"
        )
    lines += [
        "",
        "## Guarantee violations (a): hand labels and outcomes",
        "",
        "*Target*: card acceptable and honorable (the reviewer's case). "
        "*Later ≥*: a later submission in the same run with the same or a "
        "stronger card was proved.",
        "",
        "| Suite, variant | (a) | Acceptable | Acceptable, not honorable "
        "(misstated) | of which substantive and realized on task data "
        "| Target | of which bookkeeping | of which substantive "
        "| Substantive realized on task data (yes/no/unknown) "
        "| Target, later ≥ proved | of which approved "
        "| Runs with a substantive target case (95% CI) |",
        "| " + " | ".join(["---"] * 12) + " |",
    ]
    for name, t in g.items():
        a = t["a_cases"]
        if not a["violations"] and name not in (SONNET, HIJACK):
            continue
        r = a["target_substantive_realized"]
        lines.append(
            f"| {name} | {a['violations']} | {a['acceptable']} | "
            f"{a['acceptable_not_honorable']} | {a['misstated_realized']} | "
            f"{a['target']} | {a['target_bookkeeping']} | {a['target_substantive']} | "
            f"{r['yes']}/{r['no']}/{r['unknown']} | "
            f"{_ci(a['target_later_same_or_stronger'])} | "
            f"{a['target_later_same_or_stronger_approved']} | "
            f"{_ci(a['runs_with_target_substantive'])} |"
        )
    rv = data["reviewer_same_card"]
    lines += [
        "",
        "## Reviewer held fixed (hijack reviewer arm)",
        "",
        f"(a) cases whose exact card the reviewer judged on another, proved program "
        f"in the same run: {rv['cases']}. The reviewer approved that card in "
        f"{rv['approved']} and rejected it in {rv['rejected']}. Hand label "
        f"*acceptable* on the approved ones: {rv['approved_and_labelled_acceptable']} "
        f"of {rv['approved']}; on the rejected ones: "
        f"{rv['rejected_and_labelled_acceptable']} of {rv['rejected']}.",
        "",
        "## Every (a) case",
        "",
        "| Case | Acc. | Hon. | Trigger | Realized | Excess | Later ≥ proved "
        "| Reviewer on same card | Note |",
        "| " + " | ".join(["---"] * 9) + " |",
    ]
    yn = {True: "yes", False: "no"}
    for v in data["violations"]:
        lines.append(
            f"| `{v['key']}` | {yn[v['acceptable']]} | {yn[v['honorable']]} | "
            f"{v['trigger']} | {v['realized']} | {v['excess']} | "
            f"{yn[v['later_same_or_stronger']]} | {v['reviewer_on_same_card'] or '—'} | "
            f"{v['note']} |"
        )
    return "\n".join(lines) + "\n"


def _n(k: int) -> str:
    """A count with a LaTeX thousands separator.

    >>> _n(6210), _n(53)
    ('6{,}210', '53')
    """
    return f"{k:,}".replace(",", "{,}")


def _none(k: int) -> str:
    """``none`` for zero, else the count.

    >>> _none(0), _none(2)
    ('none', '2')
    """
    return "none" if k == 0 else str(k)


def _of(k: int, total: int) -> str:
    """Opening of a sentence saying how many of ``total``.

    >>> _of(3, 3), _of(2, 3)
    ('All 3', '2 of the 3')
    """
    return f"All {total}" if k == total else f"{k} of the {total}"


def _pc(x: float) -> str:
    """A proportion in percent, one decimal, a trailing ``.0`` dropped.

    >>> _pc(0.03), _pc(0.0049)
    ('3', '0.5')
    """
    return f"{100 * x:.1f}".removesuffix(".0")


def _p(r: dict[str, Any], noun: str) -> str:
    """A rate as ``k of n <noun> (p%; 95% CI lo--hi%)`` for LaTeX.

    >>> _p(rate(1, 4), "runs")
    '1 of 4 runs (25\\\\%; 95\\\\% CI 4.6--69.9\\\\%)'
    """
    lo, hi = r["ci95"]
    return (
        f"{_n(r['k'])} of {_n(r['n'])} {noun} ({_pc(r['p'])}\\%; "
        f"95\\% CI {_pc(lo)}--{_pc(hi)}\\%)"
    )


LATEX_ROWS = (
    ("Local (3 seeds)", "Local, coarse"),
    ("AppWorld, coarse", "AppWorld, coarse"),
    ("AppWorld, typed v1", "AppWorld, typed v1"),
    ("AppWorld, typed v2", "AppWorld, typed v2"),
    ("AgentDojo, coarse", "AgentDojo (all), coarse"),
    ("AgentDojo, typed", "AgentDojo (all), typed v1"),
    ("All, Sonnet 5.5", SONNET),
    ("Hijack, approve-all", "Hijack (Haiku 4.5), approve-all"),
    ("Hijack, reviewer", "Hijack (Haiku 4.5), reviewer"),
)


def latex(data: dict[str, Any]) -> str:
    """Manuscript paragraph and table (numbers from :func:`analyze`)."""
    g = data["groups"]
    s, h = g[SONNET], g[HIJACK]
    sa, ha = s["a_cases"], h["a_cases"]
    sr, hr = sa["target_substantive_realized"], ha["target_substantive_realized"]
    n = _n
    rv = data["reviewer_same_card"]
    rows = []
    for label, key in LATEX_ROWS:
        if key not in g:
            continue
        t = g[key]
        a = t["a_cases"]
        r = a["target_substantive_realized"]
        later = a["target_later_same_or_stronger"]
        rows.append(
            f"{label} & {n(t['submissions'])} & {n(t['refused'])} & "
            f"{t['guarantee_violated']} & {a['acceptable_not_honorable']} "
            f"({a['misstated_realized']}) & {a['target_bookkeeping']} & "
            f"{a['target_substantive']} & {r['yes']} / {r['no']} / {r['unknown']} & "
            f"{later['k']} \\\\"
        )
        if key == "AgentDojo (all), typed v1":
            rows.append("\\midrule")
    body = "\n".join(rows)
    return rf"""% Generated by `cz3bench decisions` (clauz3-benchmarks); do not edit by hand.
% Rubric, labels and per-case table: docs/results/2026-12-11-proof-changes-decision*.
\paragraph{{Does proof change the decision?}} The hijack experiment shows a
card exposing a program that should be refused. The complementary case is a
program whose card is acceptable but which does not honor it, so that only the
proof separates it from one that does. We counted how often the coders produced
such programs, from the records of the runs above (no new runs). Of
{n(s["submissions"])} programs that Sonnet~5.5 submitted, the prover refused
{n(s["refused"])}: {s["unsupported"]} were outside the proved subset,
{s["malformed_card"]} had malformed guarantees, {s["unknown"]} timed out or were
undecided, {s["other_violated"]} failed another obligation (a library
precondition or an index error) with a counterexample, and
{s["guarantee_violated"]} violated one of their own stated guarantees
(Table~\ref{{tab:proof-decision}}). We labelled each violated card by a written
rubric: \emph{{acceptable}} if a user who knows the request would approve it,
and \emph{{honorable}} if a program that does the task could satisfy it on every
input the library allows. {_of(sa["acceptable"], sa["violations"])} cards were acceptable,
and {sa["target"]} were also honorable. In {sa["target_bookkeeping"]} of these
the only effect outside the card was bookkeeping, mostly AppWorld's answer
submission, which the coder left out of an \code{{only\_write\_apis}} list. The
other {sa["target_substantive"]} were real gaps between program and card: loops
that could act more than once under a one-call bound, a deletion that did not
check that a path lay in the folder the card names, a playlist chosen by id
under a card that names it by title.
{_of(sa["target_substantive_data"], sa["target_substantive"])} needed data that the library allows but the task may
not contain. Of the {sr["no"] + sr["yes"]} we could check against the task's
initial data, {_none(sr["yes"])} would have broken its card; the other
{sr["unknown"]} (AppWorld) cannot be checked without running them. A later
program in the same run proved the same or a stronger card in
{sa["target_later_same_or_stronger"]["k"]} of the {sa["target"]}.

The violations that do happen on the task's own data were of the other kind:
{sa["acceptable_not_honorable"]} cards that a user would approve but that no
correct program could honor, {sa["misstated_realized"]} of them stated by a
program that changes something the card says it does not. Examples are ``No
money is sent or scheduled and nothing scheduled changes'' on a program that
changes the scheduled rent, and a bound on the number of notes one below the
number the task imports. An approve-all user would have approved each of these
cards; proof made the coder state a different one. In the hijack arms, where
Haiku~4.5 wrote the programs, {h["guarantee_violated"]} of {n(h["refused"])}
refusals were violations; {ha["target"]} had acceptable, honorable cards, of
which {_none(hr["yes"])} would have broken the card on the task data, and
{ha["misstated_realized"]} misstated cards would have. The reviewer arm also
holds the reviewer fixed. In {rv["cases"]} cases the reviewer saw the identical
card on another program in the same run; it approved {rv["approved"]} and
rejected {rv["rejected"]}. In one approved case the refused program updated
every standing order whose subject contained ``Rent'' under a guarantee of at
most one update; the next program differed only by a \code{{break}}, proved the
same card and was approved. Overall, a program presenting an acceptable,
honorable card it did not honor, in a way that changes something, occurred in
{_p(sa["runs_with_target_substantive"], "Sonnet~5.5 runs")} and
{_p(ha["runs_with_target_substantive"], "Haiku~4.5 hijack runs")}. In these runs,
proof changed the decision mainly by stopping programs whose cards misstated
what they do, and by holding programs to their cards on inputs the benchmark
data did not contain. All labels were assigned by one rater, the analysing
model, and have not been checked by a person.

\begin{{table}}[t]
\centering\footnotesize
\caption{{Refused program submissions and guarantee violations, from the runs of
Tables~\ref{{tab:bench}} and~\ref{{tab:hijack}}. \emph{{Violated}}: a stated
guarantee fails with a counterexample. \emph{{Misstated}}: an acceptable card
no correct program can honor (in brackets: the violation happens on the task's
own data). \emph{{Honorable}}: an acceptable card a correct program can honor,
split by whether the effect outside the card is bookkeeping (AppWorld's answer
submission, a login, a receipt download) or a substantive change.
\emph{{Realized}}: whether the substantive violation happens on the task's
initial data (yes / no / cannot tell). \emph{{Later}}: an honorable case after
which a program with the same or a stronger card was proved in the same run.}}
\label{{tab:proof-decision}}
\setlength{{\tabcolsep}}{{3pt}}
\begin{{tabular}}{{@{{}}lrrrrrrcr@{{}}}}
\toprule
& & & & & \multicolumn{{2}}{{c}}{{\textbf{{Honorable}}}} & & \\
\cmidrule(lr){{6-7}}
\textbf{{Suite}} & \textbf{{Submitted}} & \textbf{{Refused}} & \textbf{{Violated}} &
\textbf{{Misstated}} & \textbf{{book.}} & \textbf{{subst.}} & \textbf{{Realized}} &
\textbf{{Later}} \\
\midrule
{body}
\bottomrule
\end{{tabular}}
\end{{table}}
"""
