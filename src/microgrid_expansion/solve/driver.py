"""Solve the tree programme, with the project's solver and its silences."""
from __future__ import annotations

import math
from dataclasses import dataclass

from ..settings import ProjectSettings, default_settings

#: Terminations that stop a solve before it has proven anything about its optimum. linopy
#: files every one of them under the status ``ok``, beside ``optimal``, so the status alone
#: cannot tell a closed solve from one that ran out of time: a 49-node programme stopped at
#: 3 600 s with an incumbent ten times its bound reported ``ok`` (section 14, point 39).
LIMITS = frozenset({"time_limit", "iteration_limit", "terminated_by_limit",
                    "suboptimal", "imprecise", "user_interrupt", "resource_interrupt"})

#: Gurobi's own status codes, read in place of linopy's translation, which files a solve
#: stopped on its solution limit as ``optimal`` and one stopped on its memory or work limit
#: as an internal error -- the second read as no plan at all, and its box discarded as
#: though it were empty. Read too when linopy raises before it can report anything: a
#: solve stopped on a limit with no incumbent leaves no solution for it to collect.
_GUROBI_TERMINATION = {2: "optimal", 3: "infeasible", 4: "infeasible_or_unbounded",
                       5: "unbounded", 7: "iteration_limit", 8: "terminated_by_limit",
                       9: "time_limit", 10: "terminated_by_limit", 11: "user_interrupt",
                       13: "suboptimal", 16: "terminated_by_limit",
                       17: "resource_interrupt"}

#: Relative slack on the tolerance before a gap counts as above it: the solvers compare
#: the same ratio in floating point and stop at it, not strictly below it.
_TOLERANCE_SLACK = 1e-9

#: Both solvers' own relative gap, which is what a solve meets when nothing is passed.
SOLVER_DEFAULT_GAP = 1e-4


def _finite_or_none(value: float) -> float | None:
    return float(value) if isinstance(value, (int, float)) and math.isfinite(value) else None


@dataclass
class Solution:
    """What a solve returns beyond the objective.

    ``objective`` is the best feasible plan the solver found. On a mixed-integer programme
    that is an *upper* bound on the programme's own optimum, because the solver stops at a
    tolerance rather than at zero; ``dual_bound`` is the guaranteed lower one. The two are
    not interchangeable, and the difference decides whether a certificate is a certificate:
    a bound used to discard a box must minorise every plan in it, and the incumbent does
    not. On this tree the two differ by of the order of a hundredth of a per cent, which is
    small enough to be invisible and large enough to prune the optimum.

    ``termination`` is why the solver stopped, ``tolerance`` the relative gap it was asked
    to close and ``time_limit_s`` the wall-clock budget it was given. A solve can stop on its
    limit with an incumbent far above its bound, and linopy's status still reads ``ok``;
    :attr:`above_tolerance` is what says so, and :meth:`refuse_if_stopped` is what keeps
    such a plan from being read as the programme's optimum.
    """

    status: str
    objective: float
    seconds: float
    dual_bound: float = float("nan")
    termination: str = ""
    tolerance: float = float("nan")
    time_limit_s: float = float("nan")

    @property
    def has_plan(self) -> bool:
        """Whether the solver handed back a feasible plan at all."""
        return math.isfinite(self.objective)

    @property
    def stopped(self) -> bool:
        """The solver stopped on a limit, not on a proof."""
        return self.termination in LIMITS

    @property
    def bound(self) -> float:
        """The value safe to use as a lower bound, whatever the solver reported.

        A solve that proved nothing feasible bounds at infinity, which is what lets a search
        discard an empty box. One stopped on a limit before finding a plan has proven no
        such thing: its bound is its dual bound, or nothing at all, never infinity. Read as
        infinity, as it once would have been, a box whose solve ran out of time before its
        first incumbent would have been discarded with every plant in it.
        """
        if not self.has_plan:
            if self.stopped:
                return self.dual_bound if math.isfinite(self.dual_bound) else -float("inf")
            return float("inf")
        if self.dual_bound != self.dual_bound:            # no dual bound was available
            return self.objective
        return min(self.dual_bound, self.objective)

    @property
    def mip_gap(self) -> float:
        """Relative distance still open between the incumbent and the dual bound.

        ``nan`` when there is nothing to measure (no plan, or no dual bound reported);
        infinite when the solver stopped before bounding anything, which is a gap and the
        widest there is.
        """
        if not self.has_plan or self.objective == 0.0 or self.dual_bound != self.dual_bound:
            return float("nan")
        if not math.isfinite(self.dual_bound):
            return float("inf")
        return abs(self.objective - self.dual_bound) / abs(self.objective)

    @property
    def declared_tolerance(self) -> float:
        """The gap the solve was asked to close, the solvers' own where none was passed."""
        return (self.tolerance if math.isfinite(self.tolerance) and self.tolerance > 0
                else SOLVER_DEFAULT_GAP)

    @property
    def above_tolerance(self) -> bool:
        """The solve stopped before it closed to the tolerance it was asked for.

        Read on the gap where there is one, so that a solve stopped on its limit just as
        it closed is not refused; on the termination where there is none, a pure linear
        programme having no gap to report and a limit reached with no incumbent having no
        plan to measure it on.
        """
        gap = self.mip_gap
        if gap != gap:
            return self.stopped
        return gap > self.declared_tolerance * (1.0 + _TOLERANCE_SLACK) + _TOLERANCE_SLACK

    def record(self) -> dict:
        """What a summary keeps of the solve: enough to tell a closed one from a stopped one."""
        return {"status": str(self.status), "termination": self.termination or None,
                "objective_usd": _finite_or_none(self.objective),
                "bound_usd": _finite_or_none(self.bound),
                "mip_gap": _finite_or_none(self.mip_gap),
                "tolerance": self.declared_tolerance,
                "time_limit_s": _finite_or_none(self.time_limit_s),
                "seconds": round(float(self.seconds), 1),
                "above_tolerance": bool(self.above_tolerance)}

    def refuse_if_stopped(self, accept_stopped: bool = False,
                          what: str = "the programme") -> "Solution":
        """Refuse a plan whose solve stopped above its tolerance, unless told to accept it.

        Such a plan is a feasible plan and nothing more: it is not the programme's optimum,
        a price read against it is not the price, and a descent started from it starts
        wherever the solver happened to be. The bound stays valid and is in the message.
        ``accept_stopped`` lets a caller descend from it anyway, and the summary's record
        of the solve then says that it did. A solve stopped before any plan is refused
        whatever is asked, there being nothing to descend from.
        """
        if not self.above_tolerance or (accept_stopped and self.has_plan):
            return self
        raise StoppedSolve(self, what)


class StoppedSolve(RuntimeError):
    """A plan was asked of a solve that stopped above its tolerance."""

    def __init__(self, solution: Solution, what: str = "the programme"):
        self.solution = solution
        gap = solution.mip_gap
        reached = (f"at a gap of {100.0 * gap:.3g} %" if gap == gap
                   else "before any plan was found")
        plan = (f"its plan, {solution.objective:,.0f} $, is not the optimum and is not "
                "handed to the descent; " if solution.has_plan else "")
        bound = (f"its bound, {solution.bound:,.0f} $, stays valid"
                 if math.isfinite(solution.bound) else "it bounds nothing")
        super().__init__(
            f"{what} stopped on {solution.termination or 'a limit'} {reached}, against a "
            f"declared tolerance of {100.0 * solution.declared_tolerance:.3g} % "
            f"({solution.seconds:,.0f} s): {plan}{bound}. Give it more time, or pass "
            "--accept-stopped-solve to descend from the plan it stopped at.")


#: What the project's solver settings are called by each solver. A limit declared and never
#: passed is worse than no limit: the figure sits in the settings, the interface offers it,
#: and the solve runs until it finishes whatever the project asked for.
SOLVER_NAMES = {
    "gurobi": {"time_limit_s": "TimeLimit", "threads": "Threads", "mip_gap": "MIPGap"},
    "highs": {"time_limit_s": "time_limit", "threads": "threads",
              "mip_rel_gap": "mip_rel_gap"},
}


def solver_limits(settings: ProjectSettings, name: str) -> dict:
    """The project's solver limits, under the names ``name`` answers to.

    The time limit is always passed. Threads are passed only when the project names a
    number: zero means *every core*, which is already what both solvers do, and sending it
    explicitly would differ from the default on a solver this project has not met.

    The tolerance is passed as well, and the figure it passes was the defect rather than
    the wiring: one per cent was declared and never sent, while every bound here was
    computed at the solvers' own tolerance, a hundredth of that. Sending the declared
    figure would have loosened every stored result at once, and the gap a certificate
    reports would have been partly the solver's slack rather than the price of myopia. The
    declaration is now the figure the results came from, so it can be sent.
    """
    names = SOLVER_NAMES.get(name, {})
    limits = {}
    if "time_limit_s" in names and settings.solver.time_limit_s:
        limits[names["time_limit_s"]] = int(settings.solver.time_limit_s)
    gap = next((names[key] for key in ("mip_gap", "mip_rel_gap") if key in names), None)
    if gap is not None and settings.solver.mip_gap:
        limits[gap] = float(settings.solver.mip_gap)
    if "threads" in names and settings.solver.threads:
        limits[names["threads"]] = int(settings.solver.threads)
    return limits


def _dual_bound(model) -> float:
    """The solver's own guaranteed lower bound, by whichever name it gives it.

    Returned as ``nan`` when the solver does not expose one -- a pure linear programme has
    no gap to report, and a solver this project has not met should degrade to the incumbent
    rather than to a wrong number.
    """
    backend = getattr(model, "solver_model", None)
    if backend is None:
        return float("nan")
    for attribute in ("ObjBound", "objbound"):            # Gurobi
        value = getattr(backend, attribute, None)
        if isinstance(value, (int, float)):
            return float(value)
    try:                                                   # HiGHS
        return float(backend.getInfo().mip_dual_bound)
    except Exception:                                      # noqa: BLE001 - absent is fine
        return float("nan")


def _declared(options: dict, name: str) -> tuple[float, float]:
    """The tolerance and the time limit a solve is handed, under whichever names it takes."""
    names = SOLVER_NAMES.get(name, {})
    gap_name = next((names[k] for k in ("mip_gap", "mip_rel_gap") if k in names), None)
    limit_name = names.get("time_limit_s")
    gap = options.get(gap_name) if gap_name else None
    limit = options.get(limit_name) if limit_name else None
    return (float(gap) if gap is not None else float("nan"),
            float(limit) if limit is not None else float("nan"))


def _termination(model, name: str) -> str:
    """Why the solver stopped: Gurobi's own code where it is Gurobi, linopy's name else."""
    if name == "gurobi":
        backend = getattr(model, "solver_model", None)
        try:
            return _GUROBI_TERMINATION.get(int(backend.Status), "other")
        except Exception:                                  # noqa: BLE001 - fall back below
            pass
    value = getattr(model, "termination_condition", None)
    value = getattr(value, "value", value)
    return str(value) if value else ""


def tree_solver_options(cfg, solver: str, overrides: dict | None = None) -> dict:
    """The options a solve of the tree's programme is handed, its tolerance included.

    The tree's own tolerance (``ModelConfig.tree_gap``, 0.1 % on the sets' own lines) under
    the name ``solver`` answers to, unless ``overrides`` already states a gap: a study that
    asks for one on its command line is saying something the default cannot.
    """
    options = dict(overrides or {})
    names = SOLVER_NAMES.get(solver, {})
    gap_name = next((names[k] for k in ("mip_gap", "mip_rel_gap") if k in names), None)
    gap = cfg.tree_gap()
    if gap_name is not None and gap is not None and gap_name not in options:
        options[gap_name] = gap
    return options


def solve_tree(programme, settings: ProjectSettings | None, cfg, **overrides) -> Solution:
    """Solve the tree's programme at the tree's own tolerance (point 43 of section 14).

    :func:`solve` with ``cfg``'s solver and :func:`tree_solver_options`. The project's time
    limit stays the guard, and a solve stopped above the tolerance it was handed is read as
    stopped by :meth:`Solution.refuse_if_stopped`, as before.
    """
    name = overrides.pop("solver", None) or cfg.solver
    return solve(programme, settings, solver=name,
                 **tree_solver_options(cfg, name, overrides))


def solve(programme, settings: ProjectSettings | None = None, **overrides) -> Solution:
    """Solve a built programme and report its status honestly.

    A programme that does not solve returns an infinite objective rather than raising: over
    a tree, one architecture may hold no feasible plan at all — an array ceiling that no
    inverter in the catalogue can satisfy, say — and that is a result the search uses, not
    an error it should abort on.

    Why it stopped is returned beside the status, which does not say: linopy reports ``ok``
    for a solve stopped on its time limit as for one closed to its tolerance. A solve
    stopped before its first incumbent returns no plan and its dual bound, under either
    solver; Gurobi leaves linopy nothing to collect then, and its own record is read.
    """
    import time

    settings = default_settings() if settings is None else settings
    name = overrides.pop("solver", None) or settings.solver.name
    quiet = {"highs": {"output_flag": False}, "gurobi": {"OutputFlag": 0}}
    if name == "gurobi":
        import gurobipy
        gurobipy.setParam("OutputFlag", 0)

    options = dict(quiet.get(name, {}))
    options.update(solver_limits(settings, name))
    # What the caller asks for wins over what the project declares: a study that states a
    # tolerance or a memory cap for one solve is saying something the settings cannot.
    options.update(overrides)
    tolerance, time_limit = _declared(options, name)
    started = time.time()
    try:
        programme.model.solve(solver_name=name, progress=False, **options)
    except AttributeError:
        # Gurobi stopped on a limit with no incumbent, and linopy asked it for one.
        backend = getattr(programme.model, "solver_model", None)
        if backend is None or getattr(backend, "SolCount", 1) != 0:
            raise
        return Solution(status="ok", objective=float("inf"),
                        seconds=time.time() - started,
                        dual_bound=_dual_bound(programme.model),
                        termination=_GUROBI_TERMINATION.get(int(backend.Status), "other"),
                        tolerance=tolerance, time_limit_s=time_limit)
    status = str(programme.model.status)
    termination = _termination(programme.model, name)
    value = (float(programme.model.objective.value) if "ok" in status else float("inf"))
    if value != value:                                    # no incumbent to read
        value = float("inf")
    # A solve stopped on a limit keeps a valid dual bound even when linopy calls it an
    # error and loads no plan; one that proved infeasibility has none to give.
    dual = (_dual_bound(programme.model) if "ok" in status or termination in LIMITS
            else float("nan"))
    return Solution(status=status, objective=value, seconds=time.time() - started,
                    dual_bound=dual, termination=termination, tolerance=tolerance,
                    time_limit_s=time_limit)
