"""Persistent, evidence-separated conversational CPI investigations."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from uuid import uuid4

from src.axiom.data import Plan, QueryError, catalogue, dates_in, interpret, shift
from src.axiom.registry import Registry, RegistryError
from src.axiom.runtime import execute_plan
from src.axiom.verifier import verify_record


class SessionConflict(QueryError):
    """The conversation changed while this turn was being resolved."""


class ClarificationRequired(QueryError):
    """The deterministic resolver needs an explicit scope choice."""


class InvestigationStore:
    """Small local SQLite ledger; statements and verified findings use separate tables."""

    def __init__(self, path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.path.exists():
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
        info = self.path.stat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) & 0o077):
            raise QueryError("The investigation store must be a private regular file owned by this user.")
        self._initialize()

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=3.0)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=3000")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _initialize(self):
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS investigation_session (
                    session_id TEXT PRIMARY KEY,
                    revision INTEGER NOT NULL DEFAULT 0,
                    active_scope_json TEXT,
                    graph_version_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS conversation_turn (
                    session_id TEXT NOT NULL REFERENCES investigation_session(session_id) ON DELETE CASCADE,
                    sequence INTEGER NOT NULL,
                    statement TEXT NOT NULL,
                    status TEXT NOT NULL,
                    context_action TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (session_id, sequence)
                );
                CREATE TABLE IF NOT EXISTS verified_finding (
                    session_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    ordinal INTEGER NOT NULL,
                    claim_json TEXT NOT NULL,
                    answer_json TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    verification_json TEXT NOT NULL,
                    PRIMARY KEY (session_id, sequence, ordinal),
                    FOREIGN KEY (session_id, sequence)
                        REFERENCES conversation_turn(session_id, sequence) ON DELETE CASCADE
                );
            """)
        os.chmod(self.path, 0o600)

    @staticmethod
    def _valid_id(session_id):
        if not isinstance(session_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", session_id):
            raise QueryError("Use a session ID with 1-64 letters, numbers, underscores or hyphens.")
        return session_id

    def create(self, session_id=None):
        session_id = self._valid_id(session_id or uuid4().hex)
        now = _now()
        with self._connect() as db:
            try:
                db.execute("INSERT INTO investigation_session VALUES (?,0,NULL,?,?,?)",
                           (session_id, _json({"status": "not_consulted", "version": None}), now, now))
            except sqlite3.IntegrityError as error:
                raise QueryError("That investigation session already exists.") from error
        return session_id

    def load(self, session_id):
        session_id = self._valid_id(session_id)
        with self._connect() as db:
            session = db.execute("SELECT * FROM investigation_session WHERE session_id=?", (session_id,)).fetchone()
            if session is None:
                raise QueryError("Investigation session not found.")
            turns = db.execute("SELECT * FROM conversation_turn WHERE session_id=? ORDER BY sequence",
                               (session_id,)).fetchall()
            findings = db.execute("SELECT * FROM verified_finding WHERE session_id=? ORDER BY sequence,ordinal",
                                  (session_id,)).fetchall()
        turn_values = [
            {"sequence": row["sequence"], "statement": row["statement"], "status": row["status"],
             "context_action": row["context_action"], "result": json.loads(row["result_json"]),
             "created_at": row["created_at"]}
            for row in turns
        ]
        verified = [
            {"sequence": row["sequence"], "ordinal": row["ordinal"],
             "claim": json.loads(row["claim_json"]), "answer": json.loads(row["answer_json"]),
             "evidence_references": json.loads(row["evidence_json"]),
             "verification": json.loads(row["verification_json"])}
            for row in findings
        ]
        tools = list(dict.fromkeys(
            tool for turn in turn_values for tool in turn["result"].get("executed_tools", [])
        ))
        unresolved = []
        for index, turn in enumerate(turn_values):
            question = turn["result"].get("unresolved_question")
            if not question:
                continue
            signature = _normalize_statement(turn["statement"])
            resolved_later = any(
                later["status"] == "answered" and _normalize_statement(later["statement"]) == signature
                for later in turn_values[index + 1:]
            )
            if not resolved_later:
                unresolved.append({"sequence": turn["sequence"], "statement": turn["statement"],
                                   "question": question})
        return {
            "session_id": session_id,
            "revision": session["revision"],
            "active_scope": json.loads(session["active_scope_json"]) if session["active_scope_json"] else None,
            "graph_version_consulted": json.loads(session["graph_version_json"]),
            "conversation": [{"sequence": t["sequence"], "statement": t["statement"],
                              "status": t["status"], "context_action": t["context_action"]}
                             for t in turn_values],
            "verified_findings": verified,
            "previously_executed_tools": tools,
            "unresolved_questions": unresolved,
            "created_at": session["created_at"],
            "updated_at": session["updated_at"],
        }

    def append_turn(self, session_id, expected_revision, statement, result, *, active_scope=None,
                    graph_version=None):
        session_id = self._valid_id(session_id)
        created = _now()
        graph = {"status": "consulted", "version": graph_version} if graph_version else {
            "status": "not_consulted", "version": None}
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT revision,active_scope_json FROM investigation_session WHERE session_id=?",
                                 (session_id,)).fetchone()
            if current is None:
                db.rollback()
                raise QueryError("Investigation session not found.")
            if current["revision"] != expected_revision:
                db.rollback()
                raise SessionConflict("This session changed during the turn. Reload it before continuing.")
            sequence = db.execute("SELECT COALESCE(MAX(sequence),0)+1 FROM conversation_turn WHERE session_id=?",
                                  (session_id,)).fetchone()[0]
            db.execute("INSERT INTO conversation_turn VALUES (?,?,?,?,?,?,?)",
                       (session_id, sequence, statement, result["status"], result.get("context_action", "none"),
                        _json(result), created))
            for ordinal, finding in enumerate(result.get("findings", []), 1):
                if not finding.get("verification", {}).get("verified"):
                    continue
                db.execute("INSERT INTO verified_finding VALUES (?,?,?,?,?,?,?)",
                           (session_id, sequence, ordinal, _json(finding["claim"]), _json(finding["answer"]),
                            _json(finding["evidence_references"]), _json(finding["verification"])))
            old_scope = current["active_scope_json"]
            new_scope = _json(active_scope) if active_scope is not None else old_scope
            db.execute("UPDATE investigation_session SET revision=revision+1, active_scope_json=?, graph_version_json=?, updated_at=? WHERE session_id=?",
                       (new_scope, _json(graph), created, session_id))
            db.commit()
        return sequence

    def reset(self, session_id):
        session_id = self._valid_id(session_id)
        now = _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            exists = db.execute("SELECT 1 FROM investigation_session WHERE session_id=?", (session_id,)).fetchone()
            if not exists:
                db.rollback()
                raise QueryError("Investigation session not found.")
            db.execute("DELETE FROM conversation_turn WHERE session_id=?", (session_id,))
            db.execute("DELETE FROM verified_finding WHERE session_id=?", (session_id,))
            db.execute("""UPDATE investigation_session SET revision=revision+1,
                        active_scope_json=NULL, graph_version_json=?, updated_at=? WHERE session_id=?""",
                       (_json({"status": "not_consulted", "version": None}), now, session_id))
            db.commit()


def resolve_follow_up(question, active_scope):
    """Resolve only narrow deterministic follow-ups; otherwise ask for explicit scope."""
    if not isinstance(question, str) or not question.strip() or len(question) > 2000:
        raise ClarificationRequired("Enter a nonempty question of at most 2,000 characters.")
    question = question.strip()
    try:
        return interpret(question), "independent_scope"
    except QueryError as original:
        if active_scope is None:
            raise ClarificationRequired("Establish a CPI geography, population, measure and month before this follow-up.") from original

    text = " ".join(question.casefold().replace("–", "-").split())
    current = _scope_plan(active_scope)
    national = bool(re.search(r"\b(?:national|all india|india)\b", text))
    compare = bool(re.search(r"\b(?:compare|compared|comparison|versus|\bvs\b)\b", text))
    if national and compare:
        if current.measure != "yoy":
            raise ClarificationRequired("The national comparison supports published inflation rates. Specify that measure or start a new inflation request.")
        if current.geography == "All India":
            raise ClarificationRequired("The active geography is already All India. Name a different comparison geography.")
        dates = dates_in(text)
        if len(dates) > 1:
            raise ClarificationRequired("This comparison needs one reference month; use a separate query for month-to-month changes.")
        period = dates[0] if dates else current.period
        plan = Plan("comparison", period, geography=current.geography, sector=current.sector,
                    category=current.category, measure="yoy", comparison_period=period,
                    other_geography="All India")
        return plan, "compare_with_national_same_period" if not dates else "compare_with_national_period_override"

    if re.search(r"\b(?:previous|prior|preceding) month\b|\bmonth before\b", text):
        last_claim = active_scope.get("last_verified_claim", {})
        if last_claim.get("operation", "fact") != "fact":
            raise ClarificationRequired("A relative-month follow-up needs one verified native fact. Name the statistic and period to continue an aggregate investigation.")
        if any(label.casefold() in text for label in (current.geography,)) and dates_in(text):
            return interpret(question), "independent_scope"
        if _mentions_conflicting_scope(text, current, active_scope):
            raise ClarificationRequired("This follow-up changes an entity and a relative period. Name the full geography and calendar month.")
        measure = current.measure
        if re.search(r"\b(?:index|index level)\b", text):
            measure = "index"
        elif re.search(r"\b(?:inflation|yoy|year[- ]on[- ]year|rate)\b", text):
            measure = "yoy"
        return Plan("fact", shift(current.period, -1), geography=current.geography,
                    sector=current.sector, category=current.category, measure=measure), "previous_month"

    if re.search(r"\b(?:same|keep) (?:reference )?(?:period|month)\b", text):
        # Explicitly authorizing the period is required before inheriting it across a geography change.
        try:
            parsed = interpret(question)
        except QueryError:
            parsed = None
        if parsed:
            return parsed, "independent_scope"
        geo = _geography_in(text)
        if geo and geo != current.geography and re.search(r"\b(?:inflation|yoy|index)\b", text):
            measure = "index" if re.search(r"\bindex\b", text) else "yoy"
            return Plan("fact", current.period, geography=geo, sector=current.sector,
                        category=current.category, measure=measure), "explicit_same_period_geography_change"

    if re.search(r"\b(?:what about|how about|instead|switch|change|use)\b", text):
        raise ClarificationRequired("A geography change needs its own month/year, or an explicit 'same period' instruction. The previous period was not reused.")
    raise ClarificationRequired("I could not resolve that follow-up deterministically. Restate the CPI geography, population, measure and month.")


def investigate_turn(store, session_id, question, *, registry=None):
    """Execute a conversational turn, then persist it with only verified scope updates."""
    prior = store.load(session_id)
    action = "none"
    try:
        plan, action = resolve_follow_up(question, prior["active_scope"])
        registry = registry or Registry()
        if (plan.operation == "comparison" and plan.period == plan.comparison_period
                and (plan.other_geography or plan.other_sector)):
            from src.axiom.verified_aggregation import execute_verified_comparison
            record, verdict, fact_records, fact_verdicts = execute_verified_comparison(plan, registry)
            answer = {
                "first": {"geography": plan.geography, "sector": plan.sector,
                          "published_yoy": record["result"]["first"]},
                "second": {"geography": plan.other_geography or plan.geography,
                           "sector": plan.other_sector or plan.sector,
                           "published_yoy": record["result"]["second"]},
                "first_minus_second": record["result"]["first_minus_second"],
                "unit": record["claim"]["unit"],
            }
            findings = [{"claim": fact["claim"], "answer": fact["result"],
                         "evidence_references": _evidence_references(fact),
                         "verification": fact_verdict}
                        for fact, fact_verdict in zip(fact_records, fact_verdicts, strict=True)]
            findings.append({"claim": record["claim"], "answer": answer,
                             "evidence_references": _evidence_references(record), "verification": verdict})
            tools = ["deterministic_scope_resolution", "official_cpi_retrieval",
                     "independent_fact_replay", "verified_fact_aggregation"]
        else:
            record = execute_plan(plan, registry)
            verdict = verify_record(record, registry)
            if not verdict.get("verified"):
                raise QueryError(verdict.get("error", "The independent record verification failed."))
            answer = record["result"]
            findings = [{
                "claim": record["claim"], "answer": answer,
                "evidence_references": _evidence_references(record), "verification": verdict,
            }]
            tools = ["deterministic_scope_resolution", "official_cpi_retrieval", "independent_record_verification"]
        output = {
            "status": "answered",
            "answer": answer,
            "request": record["claim"],
            "context_action": action,
            "verification": verdict,
            "findings": findings,
            "evidence_references": _evidence_references(record),
            "executed_tools": tools,
            "graph_version_consulted": None,
        }
        next_scope = active_scope_from(plan, record)
        if action == "compare_with_national_same_period":
            next_scope = prior["active_scope"]
    except ClarificationRequired as error:
        next_scope = None
        output = {"status": "clarification_required", "answer": str(error), "context_action": "clarify",
                  "unresolved_question": question, "executed_tools": ["deterministic_scope_resolution"],
                  "graph_version_consulted": None}
    except (QueryError, RegistryError, OSError, sqlite3.Error) as error:
        next_scope = None
        output = {"status": "unavailable", "answer": str(error), "context_action": action,
                  "unresolved_question": question, "executed_tools": ["deterministic_scope_resolution", "official_cpi_retrieval"],
                  "graph_version_consulted": None}
    store.append_turn(session_id, prior["revision"], question, output, active_scope=next_scope)
    return {"session_id": session_id, **output}


def active_scope_from(plan, record):
    """Save the selected scope only after independent source and arithmetic verification."""
    claim = record["claim"]
    operands = record["operands"]
    native = operands[0]
    labels = {code: label for code, label, _ in catalogue()["categories"]}
    return {
        "dataset": "CPI",
        "native_binding": {"base_year": 2024, "series": plan.series,
                           "geography": plan.geography, "population": plan.sector,
                           "category_code": plan.category, "category_label": labels.get(plan.category, plan.category)},
        "geography": plan.geography,
        "population": plan.sector,
        "period": plan.period,
        "release_vintage": {"status": native.get("status"), "vintage_kind": native.get("vintage_kind"),
                            "vintage": native.get("vintage"), "source_snapshot_sha256": record.get("snapshot_sha256")},
        "selected_measure": {"measure": plan.measure,
                             "unit": "index_point" if plan.measure == "index" else "percent_yoy"},
        "last_verified_claim": claim,
        "last_verified_answer": record["result"],
        "last_evidence_references": _evidence_references(record),
        "graph_version_consulted": {"status": "not_consulted", "version": None},
    }


def _scope_plan(scope):
    binding = scope["native_binding"]
    return Plan("fact", scope["period"], geography=binding["geography"], sector=binding["population"],
                category=binding["category_code"], measure=scope["selected_measure"]["measure"],
                series=binding.get("series", "Current"))


def _geography_in(text):
    from src.axiom.factual_semantics import aliases, normalize
    hits = {place for label, choices in aliases()["geography"].items()
            if re.search(rf"(?<!\w){re.escape(label)}(?!\w)", normalize(text)) for place in choices}
    return next(iter(hits)) if len(hits) == 1 else None


def _mentions_conflicting_scope(text, current, active_scope):
    normalized_scope = " ".join(current.geography.casefold().split())
    if re.search(r"\b(?:switch|change|different|another|instead)\b", text):
        return True
    has_locator = re.search(r"\b(?:in|to|for)\s+(?!the\s+(?:previous|prior|preceding)\b|"
                            r"(?:previous|prior|preceding|same|that)\b)[a-z]", text)
    names_current = normalized_scope in text
    if has_locator and not names_current:
        return True

    active = current.category
    native = active_scope.get("native_binding", {})
    # Permit the exact active scope plus a small set of ordinary follow-up words.
    scope_tokens = set(re.findall(r"[a-z]+", " ".join((
        current.geography, current.sector, active, native.get("category_label", ""),
    )).casefold()))
    allowed = {"what", "was", "whats", "s", "the", "for", "in", "of", "on", "at", "and",
               "how", "about", "it", "same", "previous", "prior", "preceding", "month", "months",
               "before", "earlier", "observation", "published", "cpi", "consumer", "price", "index",
               "inflation", "yoy", "year", "over", "rate", "annual", "please", "could", "you",
               "show", "give", "report", "tell", "me", "geography", "population", "measure", "series"}
    return any(token not in allowed and token not in scope_tokens
               for token in re.findall(r"[a-z]+", text))


def _evidence_references(record):
    return [{"kind": operand["kind"], "id": operand.get("id"), "period": operand.get("period"),
             "source": operand.get("source"), "vintage": operand.get("vintage"), "status": operand.get("status")}
            for operand in record["operands"]] + [{"kind": "document", **document} for document in record["documents"]]


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _normalize_statement(value):
    return " ".join(value.casefold().split()).rstrip("?.!")
