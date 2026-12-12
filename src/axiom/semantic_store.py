"""Versioned, local persistence for semantic projections, runs and review."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import re
import sqlite3
from pathlib import Path

from src.discovery.fixtures import ROOT
from src.axiom.semantic_contracts import canonical, digest

STORE = ROOT / ".axiom" / "semantic.sqlite"

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS projection(
 id TEXT PRIMARY KEY, schema_version INTEGER NOT NULL, created_at TEXT NOT NULL,
 manifest_digest TEXT NOT NULL, datasets TEXT NOT NULL, term_count INTEGER NOT NULL,
 edge_count INTEGER NOT NULL, missing_datasets TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS source_term(
 projection_id TEXT NOT NULL REFERENCES projection(id),
 id TEXT NOT NULL, dataset TEXT NOT NULL, namespace TEXT NOT NULL, code TEXT NOT NULL,
 label TEXT NOT NULL, parent_id TEXT, attributes TEXT NOT NULL, evidence_id TEXT NOT NULL,
 PRIMARY KEY(projection_id,id)
);
CREATE INDEX IF NOT EXISTS source_term_lookup ON source_term(projection_id,dataset,label);
CREATE INDEX IF NOT EXISTS source_term_code ON source_term(projection_id,dataset,namespace,code);
CREATE TABLE IF NOT EXISTS source_term_token(
 projection_id TEXT NOT NULL, term_id TEXT NOT NULL, token TEXT NOT NULL,
 PRIMARY KEY(projection_id,term_id,token),
 FOREIGN KEY(projection_id,term_id) REFERENCES source_term(projection_id,id)
);
CREATE INDEX IF NOT EXISTS term_token_lookup ON source_term_token(projection_id,token,term_id);
CREATE TABLE IF NOT EXISTS source_term_ngram(
 projection_id TEXT NOT NULL, term_id TEXT NOT NULL, gram TEXT NOT NULL,
 PRIMARY KEY(projection_id,term_id,gram),
 FOREIGN KEY(projection_id,term_id) REFERENCES source_term(projection_id,id)
);
CREATE INDEX IF NOT EXISTS term_ngram_lookup ON source_term_ngram(projection_id,gram,term_id);
CREATE TABLE IF NOT EXISTS native_binding(
 projection_id TEXT NOT NULL REFERENCES projection(id), term_id TEXT NOT NULL,
 dataset TEXT NOT NULL, series_id TEXT NOT NULL, capture_id TEXT NOT NULL,
 selector TEXT NOT NULL, descriptor_digest TEXT NOT NULL,
 PRIMARY KEY(projection_id,term_id,series_id,capture_id),
 FOREIGN KEY(projection_id,term_id) REFERENCES source_term(projection_id,id)
);
CREATE INDEX IF NOT EXISTS binding_series ON native_binding(projection_id,dataset,series_id,capture_id);
CREATE TABLE IF NOT EXISTS semantic_run(
 id TEXT PRIMARY KEY, projection_id TEXT NOT NULL REFERENCES projection(id),
 mode TEXT NOT NULL, model_config TEXT NOT NULL, budget TEXT NOT NULL,
 started_at TEXT NOT NULL, status TEXT NOT NULL, summary TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS run_event(
 run_id TEXT NOT NULL REFERENCES semantic_run(id), sequence INTEGER NOT NULL,
 kind TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL,
 PRIMARY KEY(run_id,sequence)
);
CREATE TABLE IF NOT EXISTS evidence(
 id TEXT PRIMARY KEY, dataset TEXT NOT NULL, capture_id TEXT NOT NULL,
 authority TEXT NOT NULL, locator TEXT NOT NULL, digest TEXT NOT NULL, content TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claim(
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES semantic_run(id),
 version INTEGER NOT NULL, subject_id TEXT NOT NULL, relation TEXT NOT NULL,
 object_id TEXT NOT NULL, scope TEXT NOT NULL, rationale TEXT NOT NULL,
 evidence_ids TEXT NOT NULL, obligations TEXT NOT NULL, alternatives TEXT NOT NULL,
 status TEXT NOT NULL, predecessor TEXT, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS claim_status ON claim(status,run_id);
CREATE TABLE IF NOT EXISTS claim_dependency(
 claim_id TEXT NOT NULL REFERENCES claim(id), kind TEXT NOT NULL, dependency_key TEXT NOT NULL,
 PRIMARY KEY(claim_id,kind,dependency_key)
);
CREATE INDEX IF NOT EXISTS dependency_key ON claim_dependency(kind,dependency_key);
CREATE TABLE IF NOT EXISTS decision(
 sequence INTEGER PRIMARY KEY AUTOINCREMENT, claim_id TEXT NOT NULL REFERENCES claim(id),
 decision TEXT NOT NULL, reviewer TEXT NOT NULL, reason TEXT NOT NULL,
 expected_graph_version TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS amendment_review_receipt(
 decision_sequence INTEGER PRIMARY KEY REFERENCES decision(sequence), review_digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS graph_version(
 id TEXT PRIMARY KEY, parent_id TEXT, projection_id TEXT NOT NULL REFERENCES projection(id),
 digest TEXT NOT NULL, created_at TEXT NOT NULL, decision_sequence INTEGER,
 edges_json TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS active_graph(
 singleton INTEGER PRIMARY KEY CHECK(singleton=1), graph_id TEXT NOT NULL REFERENCES graph_version(id)
);
CREATE TABLE IF NOT EXISTS claim_status_event(
 sequence INTEGER PRIMARY KEY AUTOINCREMENT, claim_id TEXT NOT NULL REFERENCES claim(id),
 status TEXT NOT NULL, reason TEXT NOT NULL, projection_id TEXT NOT NULL REFERENCES projection(id),
 created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS claim_status_latest ON claim_status_event(claim_id,sequence);
CREATE TABLE IF NOT EXISTS semantic_concept(
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES semantic_run(id), label TEXT NOT NULL,
 definition TEXT NOT NULL, source_term_ids TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS investigation_candidate(
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES semantic_run(id),
 projection_id TEXT NOT NULL REFERENCES projection(id), origin TEXT NOT NULL,
 left_binding TEXT NOT NULL, right_binding TEXT NOT NULL, profile_id TEXT NOT NULL,
 qualification TEXT NOT NULL, selection_lineage TEXT NOT NULL,
 semantic_authority TEXT NOT NULL, hypothesis_id TEXT, claim_id TEXT,
 status TEXT NOT NULL, blockers TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS investigation_candidate_run
 ON investigation_candidate(run_id,origin,status);
CREATE TABLE IF NOT EXISTS investigation_hypothesis(
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES semantic_run(id),
 projection_id TEXT NOT NULL REFERENCES projection(id), version INTEGER NOT NULL,
 predecessor TEXT, payload TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS investigation_plan(
 id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL REFERENCES investigation_candidate(id),
 plan TEXT NOT NULL, outcome TEXT NOT NULL, replay TEXT NOT NULL, created_at TEXT NOT NULL
);
"""


def now():
    return datetime.now(timezone.utc).isoformat()


def connect(path=STORE, *, write=False):
    path = Path(path)
    if write:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


@contextmanager
def reader(path=STORE):
    db = connect(path)
    try:
        yield db
    finally:
        db.close()


@contextmanager
def writer(path=STORE):
    db = connect(path, write=True)
    try:
        db.executescript(SCHEMA)
        columns = {row[1] for row in db.execute("PRAGMA table_info(graph_version)")}
        if "edges_json" not in columns:
            db.execute("ALTER TABLE graph_version ADD COLUMN edges_json TEXT NOT NULL DEFAULT '[]'")
        db.execute("PRAGMA user_version=1")
        with db:
            yield db
    finally:
        db.close()


def put_projection(receipt, terms, evidences=(), path=STORE):
    with writer(path) as db:
        db.execute(
            "INSERT OR IGNORE INTO projection VALUES (?,?,?,?,?,?,?,?)",
            (receipt.id, receipt.schema_version, receipt.created_at, receipt.manifest_digest,
             canonical(receipt.datasets), receipt.term_count, receipt.edge_count,
             canonical(receipt.missing_datasets)),
        )
        for term in terms:
            db.execute(
                "INSERT OR IGNORE INTO source_term VALUES (?,?,?,?,?,?,?,?,?)",
                (receipt.id, term.id, term.dataset, term.namespace, term.code, term.label,
                 term.parent_id, canonical(term.attributes), term.evidence_id),
            )
            normalized = " ".join(re.findall(r"[a-z0-9]+", term.label.casefold()))
            tokens = set(re.findall(r"[a-z0-9]+", term.label.casefold()))
            tokens.update(re.findall(r"[a-z0-9]+", term.code.casefold()))
            db.executemany("INSERT OR IGNORE INTO source_term_token VALUES(?,?,?)",
                           ((receipt.id, term.id, token) for token in tokens))
            padded = "  " + normalized + "  "
            grams = {padded[index:index + 3] for index in range(max(len(padded) - 2, 0))}
            db.executemany("INSERT OR IGNORE INTO source_term_ngram VALUES(?,?,?)",
                           ((receipt.id, term.id, gram) for gram in grams))
        for item in evidences:
            db.execute("INSERT OR IGNORE INTO evidence VALUES (?,?,?,?,?,?,?)",
                       (item.id, item.dataset, item.capture_id, item.authority, item.locator,
                        item.digest, canonical(item.content)))


def put_binding(projection_id, term_id, binding, path=STORE):
    with writer(path) as db:
        db.execute(
            "INSERT OR IGNORE INTO native_binding VALUES (?,?,?,?,?,?,?)",
            (projection_id, term_id, binding.dataset, binding.series_id, binding.capture_id,
             canonical(binding.selector), binding.descriptor_digest),
        )


def add_evidence(item, path=STORE):
    with writer(path) as db:
        db.execute(
            "INSERT OR IGNORE INTO evidence VALUES (?,?,?,?,?,?,?)",
            (item.id, item.dataset, item.capture_id, item.authority, item.locator,
             item.digest, canonical(item.content)),
        )


def save_run(run_id, projection_id, mode, model_config, budget, path=STORE):
    with writer(path) as db:
        db.execute(
            "INSERT INTO semantic_run(id,projection_id,mode,model_config,budget,started_at,status) "
            "VALUES(?,?,?,?,?,?,?)",
            (run_id, projection_id, mode, canonical(model_config), canonical(budget), now(), "running"),
        )


def event(run_id, sequence, kind, payload, path=STORE):
    with writer(path) as db:
        db.execute(
            "INSERT INTO run_event VALUES(?,?,?,?,?)",
            (run_id, sequence, kind, canonical(payload), now()),
        )


def append_event(run_id, kind, payload, path=STORE):
    with writer(path) as db:
        sequence = db.execute("SELECT COALESCE(max(sequence),0)+1 FROM run_event WHERE run_id=?",
                              (run_id,)).fetchone()[0]
        db.execute("INSERT INTO run_event VALUES(?,?,?,?,?)",
                   (run_id, sequence, kind, canonical(payload), now()))
        return sequence


def finish_run(run_id, status, summary, path=STORE):
    with writer(path) as db:
        db.execute("UPDATE semantic_run SET status=?,summary=? WHERE id=?",
                   (status, summary, run_id))


def reserve_discovery_execution(run_id, scope, limits, path=STORE):
    """Atomically consume a metadata preview so repeated UI posts cannot rerun work."""
    with writer(path) as db:
        updated = db.execute(
            "UPDATE semantic_run SET status='executing' WHERE id=? "
            "AND status IN ('preview_ready','needs_clarification')", (run_id,),
        )
        if updated.rowcount != 1:
            return False
        sequence = db.execute(
            "SELECT COALESCE(max(sequence),0)+1 FROM run_event WHERE run_id=?", (run_id,),
        ).fetchone()[0]
        rows = (
            ("scope_confirmed", {"scope": scope, "input_immutable": True}),
            ("execution_started", limits),
        )
        for offset, (kind, payload) in enumerate(rows):
            db.execute("INSERT INTO run_event VALUES(?,?,?,?,?)",
                       (run_id, sequence + offset, kind, canonical(payload), now()))
        return True


def save_claim(claim, path=STORE):
    with writer(path) as db:
        values = (
            claim.id, claim.run_id, claim.version, claim.subject_id, claim.relation, claim.object_id,
            canonical(claim.scope), claim.rationale, canonical(claim.evidence_ids),
            canonical([item.__dict__ for item in claim.obligations]),
            canonical(claim.alternatives), claim.status, claim.predecessor,
        )
        db.execute("INSERT OR IGNORE INTO claim VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (*values, now()))
        stored = db.execute(
            "SELECT id,run_id,version,subject_id,relation,object_id,scope,rationale,evidence_ids,"
            "obligations,alternatives,status,predecessor FROM claim WHERE id=?", (claim.id,),
        ).fetchone()
        if tuple(stored) != values:
            raise ValueError("An immutable semantic claim ID conflicts with stored claim content.")
        for evidence_id in claim.evidence_ids:
            db.execute("INSERT OR IGNORE INTO claim_dependency VALUES (?,?,?)",
                       (claim.id, "evidence", evidence_id))
            evidence = db.execute("SELECT dataset FROM evidence WHERE id=?", (evidence_id,)).fetchone()
            if evidence:
                db.execute("INSERT OR IGNORE INTO claim_dependency VALUES (?,?,?)",
                           (claim.id, "dataset", evidence["dataset"]))
        for endpoint in (claim.subject_id, claim.object_id):
            if endpoint.startswith("term:"):
                db.execute("INSERT OR IGNORE INTO claim_dependency VALUES (?,?,?)",
                           (claim.id, "term", endpoint))
            elif endpoint.startswith("concept:"):
                concept = db.execute(
                    "SELECT source_term_ids FROM semantic_concept WHERE id=?", (endpoint,),
                ).fetchone()
                if concept:
                    db.executemany(
                        "INSERT OR IGNORE INTO claim_dependency VALUES (?,?,?)",
                        ((claim.id, "term", term_id)
                         for term_id in json.loads(concept["source_term_ids"])),
                    )


def save_concept(concept_id, run_id, label, definition, source_term_ids, path=STORE):
    with writer(path) as db:
        db.execute("INSERT OR IGNORE INTO semantic_concept VALUES (?,?,?,?,?)",
                   (concept_id, run_id, label, definition, canonical(tuple(sorted(source_term_ids)))))


def save_investigation_candidate(candidate, path=STORE):
    """Persist an exploratory candidate without changing semantic graph authority."""
    with writer(path) as db:
        db.execute(
            "INSERT OR IGNORE INTO investigation_candidate VALUES "
            "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (candidate.id, candidate.run_id, candidate.projection_id, candidate.origin,
             canonical(candidate.left.__dict__), canonical(candidate.right.__dict__),
             candidate.profile_id, canonical(candidate.qualification),
             canonical(candidate.selection_lineage), canonical(candidate.semantic_authority),
             candidate.hypothesis_id, candidate.claim_id, candidate.status,
             canonical(candidate.blockers), now()),
        )


def save_investigation_hypothesis(hypothesis, *, run_id, projection_id, version=1,
                                 predecessor=None, status="proposed", path=STORE):
    with writer(path) as db:
        db.execute(
            "INSERT OR IGNORE INTO investigation_hypothesis VALUES (?,?,?,?,?,?,?,?)",
            (hypothesis["id"], run_id, projection_id, version, predecessor,
             canonical(hypothesis), status, now()),
        )


def save_investigation_plan(plan_id, candidate_id, plan, outcome, replay, path=STORE):
    with writer(path) as db:
        db.execute(
            "INSERT OR IGNORE INTO investigation_plan VALUES (?,?,?,?,?,?)",
            (plan_id, candidate_id, canonical(plan), canonical(outcome), canonical(replay), now()),
        )


def investigation_candidates(*, run_id=None, projection_id=None, statuses=None, path=STORE):
    query = "SELECT * FROM investigation_candidate WHERE 1=1"
    values = []
    if run_id is not None:
        query += " AND run_id=?"
        values.append(run_id)
    if projection_id is not None:
        query += " AND projection_id=?"
        values.append(projection_id)
    if statuses:
        query += " AND status IN (" + ",".join("?" for _ in statuses) + ")"
        values.extend(statuses)
    with reader(path) as db:
        return tuple(dict(row) for row in db.execute(query + " ORDER BY created_at,id", values))


def investigation_hypotheses(*, run_id=None, projection_id=None, path=STORE):
    query = "SELECT * FROM investigation_hypothesis WHERE 1=1"
    values = []
    if run_id is not None:
        query += " AND run_id=?"
        values.append(run_id)
    if projection_id is not None:
        query += " AND projection_id=?"
        values.append(projection_id)
    with reader(path) as db:
        return tuple(dict(row) for row in db.execute(query + " ORDER BY created_at,id", values))


def investigation_plans(candidate_id, path=STORE):
    with reader(path) as db:
        return tuple(dict(row) for row in db.execute(
            "SELECT * FROM investigation_plan WHERE candidate_id=? ORDER BY created_at,id",
            (candidate_id,),
        ))


def set_claim_status(claim_id, status, reason, projection_id, path=STORE):
    with writer(path) as db:
        db.execute("INSERT INTO claim_status_event(claim_id,status,reason,projection_id,created_at) "
                   "VALUES(?,?,?,?,?)", (claim_id, status, reason, projection_id, now()))


def get_claim(claim_id, path=STORE):
    with reader(path) as db:
        row = db.execute("SELECT * FROM claim WHERE id=?", (claim_id,)).fetchone()
    return dict(row) if row else None


def list_claims(projection_id=None, *, run_id=None, statuses=None, path=STORE):
    with reader(path) as db:
        query = ("SELECT c.*,r.projection_id AS originating_projection_id, "
                 "COALESCE((SELECT e.status FROM claim_status_event e "
                 "WHERE e.claim_id=c.id ORDER BY e.sequence DESC LIMIT 1),c.status) AS current_status "
                 ",COALESCE((SELECT e.reason FROM claim_status_event e "
                 "WHERE e.claim_id=c.id ORDER BY e.sequence DESC LIMIT 1),'') AS current_reason "
                 "FROM claim c JOIN semantic_run r ON r.id=c.run_id WHERE 1=1")
        values = []
        if projection_id is not None:
            query += " AND r.projection_id=?"
            values.append(projection_id)
        if run_id is not None:
            query += " AND c.run_id=?"
            values.append(run_id)
        if statuses:
            placeholders = ",".join("?" for _ in statuses)
            query += (" AND COALESCE((SELECT e.status FROM claim_status_event e "
                      "WHERE e.claim_id=c.id ORDER BY e.sequence DESC LIMIT 1),c.status) IN ("
                      + placeholders + ")")
            values.extend(statuses)
        return tuple(dict(row) for row in db.execute(query + " ORDER BY c.created_at,c.id", values))


def concepts_for_run(run_id, path=STORE):
    with reader(path) as db:
        return tuple(dict(row) for row in db.execute(
            "SELECT * FROM semantic_concept WHERE run_id=? ORDER BY id", (run_id,)))


def create_graph_version(projection_id, *, edges=(), decision_sequence=None, path=STORE):
    with writer(path) as db:
        active = db.execute("SELECT graph_id FROM active_graph WHERE singleton=1").fetchone()
        parent_id = active[0] if active else None
        edge_set = tuple(sorted(edges))
        graph_digest = digest((projection_id, edge_set))
        version_id = "graph:" + graph_digest
        db.execute("INSERT OR IGNORE INTO graph_version "
                   "(id,parent_id,projection_id,digest,created_at,decision_sequence,edges_json) "
                   "VALUES(?,?,?,?,?,?,?)",
                   (version_id, parent_id, projection_id, graph_digest, now(), decision_sequence,
                    canonical(edge_set)))
        db.execute("INSERT INTO active_graph VALUES(1,?) "
                   "ON CONFLICT(singleton) DO UPDATE SET graph_id=excluded.graph_id", (version_id,))
        return version_id


def current_claim_edges(db):
    rows = db.execute(
        "SELECT c.id,COALESCE((SELECT e.status FROM claim_status_event e WHERE e.claim_id=c.id "
        "ORDER BY e.sequence DESC LIMIT 1),c.status) status FROM claim c"
    )
    return tuple(sorted((row["id"], row["status"]) for row in rows
                        if row["status"] in {"published", "reviewed"}))


def revalidate_dependencies(projection_id, *, changed=(), missing_datasets=(),
                            available_captures=None, path=STORE):
    """Append unresolved states for claims whose source definitions disappeared or changed."""
    changed = set(changed)
    missing_datasets = set(missing_datasets)
    available_captures = ({dataset: set(captures)
                           for dataset, captures in available_captures.items()}
                          if available_captures is not None else None)
    affected = []
    with writer(path) as db:
        rows = db.execute(
            "SELECT c.id,COALESCE((SELECT e.status FROM claim_status_event e WHERE e.claim_id=c.id "
            "ORDER BY e.sequence DESC LIMIT 1),c.status) AS current_status FROM claim c"
        ).fetchall()
        for row in rows:
            if row["current_status"] == "rejected":
                continue
            dependencies = db.execute(
                "SELECT kind,dependency_key FROM claim_dependency WHERE claim_id=?", (row["id"],)
            ).fetchall()
            reason = None
            for dependency in dependencies:
                if dependency["kind"] == "evidence":
                    evidence = db.execute("SELECT dataset,capture_id FROM evidence WHERE id=?",
                                        (dependency["dependency_key"],)).fetchone()
                    if not evidence:
                        reason = "A required evidence item is missing from the semantic store."
                        break
                    if (available_captures is not None
                            and evidence["capture_id"] not in available_captures.get(
                                evidence["dataset"], set())):
                        reason = "The source capture for required evidence is unavailable."
                        break
                if dependency["kind"] == "term" and dependency["dependency_key"] in changed:
                    reason = "A source term changed or disappeared in the new projection."
                    break
                if dependency["kind"] == "dataset" and dependency["dependency_key"] in missing_datasets:
                    reason = "The source capture is unavailable in the new projection."
                    break
            if reason:
                latest = db.execute(
                    "SELECT status,projection_id,reason FROM claim_status_event WHERE claim_id=? "
                    "ORDER BY sequence DESC LIMIT 1", (row["id"],),
                ).fetchone()
                if latest and latest["status"] == "unresolved" and latest["projection_id"] == projection_id \
                        and latest["reason"] == reason:
                    continue
                db.execute("INSERT INTO claim_status_event(claim_id,status,reason,projection_id,created_at) "
                           "VALUES(?,?,?,?,?)",
                           (row["id"], "unresolved", reason, projection_id, now()))
                affected.append((row["id"], reason))
        active = current_claim_edges(db)
        parent = db.execute("SELECT graph_id FROM active_graph WHERE singleton=1").fetchone()
        parent_id = parent[0] if parent else None
        graph_digest = digest((projection_id, active))
        graph_id = "graph:" + graph_digest
        db.execute("INSERT OR IGNORE INTO graph_version "
                   "(id,parent_id,projection_id,digest,created_at,edges_json) VALUES(?,?,?,?,?,?)",
                   (graph_id, parent_id, projection_id, graph_digest, now(), canonical(active)))
        db.execute("INSERT INTO active_graph VALUES(1,?) "
                   "ON CONFLICT(singleton) DO UPDATE SET graph_id=excluded.graph_id", (graph_id,))
    return tuple(affected)


def record_decision(claim_id, decision, reviewer, reason, expected_graph_version,
                    next_status, projection_id, path=STORE, *, review_digest=None):
    """Append an authenticated-by-caller decision and publish an immutable graph snapshot."""
    with writer(path) as db:
        db.execute("BEGIN IMMEDIATE")
        active = db.execute("SELECT graph_id FROM active_graph WHERE singleton=1").fetchone()
        actual_version = active[0] if active else ""
        if actual_version != expected_graph_version:
            raise ValueError("The active graph changed. Reload and review the current version.")
        claim = db.execute(
            "SELECT COALESCE((SELECT e.status FROM claim_status_event e WHERE e.claim_id=c.id "
            "ORDER BY e.sequence DESC LIMIT 1),c.status) FROM claim c WHERE c.id=?",
            (claim_id,),
        ).fetchone()
        if not claim:
            raise ValueError("Unknown semantic claim.")
        if claim[0] in {"published", "reviewed", "rejected"}:
            raise ValueError("Published or terminal claims require a new version to change.")
        cursor = db.execute(
            "INSERT INTO decision(claim_id,decision,reviewer,reason,expected_graph_version,created_at) "
            "VALUES(?,?,?,?,?,?)",
            (claim_id, decision, reviewer, reason, expected_graph_version, now()),
        )
        if review_digest:
            db.execute("INSERT INTO amendment_review_receipt VALUES (?,?)", (cursor.lastrowid, review_digest))
        db.execute("INSERT INTO claim_status_event(claim_id,status,reason,projection_id,created_at) "
                   "VALUES(?,?,?,?,?)", (claim_id, next_status, reason, projection_id, now()))
        edge_set = current_claim_edges(db)
        graph_digest = digest((projection_id, edge_set))
        graph_id = "graph:" + graph_digest
        db.execute("INSERT OR IGNORE INTO graph_version "
                   "(id,parent_id,projection_id,digest,created_at,decision_sequence,edges_json) "
                   "VALUES(?,?,?,?,?,?,?)",
                   (graph_id, actual_version, projection_id, graph_digest, now(), cursor.lastrowid,
                    canonical(edge_set)))
        db.execute("UPDATE active_graph SET graph_id=? WHERE singleton=1", (graph_id,))
        return graph_id


def graph_version(graph_id=None, path=STORE):
    with reader(path) as db:
        if graph_id is None:
            row = db.execute("SELECT g.* FROM active_graph a JOIN graph_version g ON g.id=a.graph_id "
                             "WHERE a.singleton=1").fetchone()
        else:
            row = db.execute("SELECT * FROM graph_version WHERE id=?", (graph_id,)).fetchone()
    if not row:
        return None
    result = dict(row)
    result["edges_json"] = json.loads(result["edges_json"])
    return result


def latest_projection(path=STORE):
    with reader(path) as db:
        row = db.execute("SELECT * FROM projection ORDER BY created_at DESC,id DESC LIMIT 1").fetchone()
    return dict(row) if row else None


def projection_terms(projection_id, path=STORE):
    with reader(path) as db:
        rows = db.execute("SELECT * FROM source_term WHERE projection_id=? ORDER BY dataset,namespace,code,id",
                          (projection_id,))
        return tuple({**dict(row), "attributes": json.loads(row["attributes"])} for row in rows)


def lookup_term(projection_id, term_id, path=STORE):
    with reader(path) as db:
        row = db.execute("SELECT * FROM source_term WHERE projection_id=? AND id=?",
                         (projection_id, term_id)).fetchone()
    if not row:
        return None
    result = dict(row)
    result["attributes"] = json.loads(result["attributes"])
    return result


def search_terms(projection_id, *, dataset=None, query="", limit=12, offset=0, path=STORE):
    if not 1 <= limit <= 50:
        raise ValueError("Use a term page from 1 to 50.")
    if len(query) > 120:
        raise ValueError("Search text exceeds 120 characters.")
    query_tokens = tuple(sorted(set(re.findall(r"[a-z0-9]+", query.casefold()))))
    if not query_tokens:
        import random
        grouped = {}
        for term in projection_terms(projection_id, path):
            if not dataset or term["dataset"] == dataset:
                grouped.setdefault(term["dataset"], []).append(term)
        seed = int(projection_id[-12:], 16)
        chosen = []
        for key in sorted(grouped):
            candidates = sorted(grouped[key], key=lambda term: term["id"])
            random.Random(seed ^ int(digest(key)[:12], 16)).shuffle(candidates)
            page_size = max(1, limit // max(len(grouped), 1))
            chosen.extend(candidates[offset:offset + page_size])
        return tuple(chosen[:limit])
    padded = "  " + " ".join(query_tokens) + "  "
    grams = tuple(sorted({padded[index:index + 3] for index in range(max(len(padded) - 2, 0))}))
    with reader(path) as db:
        sql = (
            "SELECT t.*,COALESCE(tok.score,0)*4+COALESCE(ng.score,0) AS rank "
            "FROM source_term t "
            "LEFT JOIN (SELECT term_id,count(*) score FROM source_term_token "
            "WHERE projection_id=? AND token IN (" + ",".join("?" for _ in query_tokens) + ") "
            "GROUP BY term_id) tok ON tok.term_id=t.id "
            "LEFT JOIN (SELECT term_id,count(*) score FROM source_term_ngram "
            "WHERE projection_id=? AND gram IN (" + ",".join("?" for _ in grams) + ") "
            "GROUP BY term_id) ng ON ng.term_id=t.id "
            "WHERE t.projection_id=? AND (COALESCE(tok.score,0)>0 OR COALESCE(ng.score,0)>=2)"
        )
        params = [projection_id, *query_tokens, projection_id, *grams, projection_id]
        if dataset:
            sql += " AND t.dataset=?"
            params.append(dataset)
        sql += " ORDER BY rank DESC,t.label COLLATE NOCASE,t.id LIMIT ? OFFSET ?"
        params.extend((limit, offset))
        return tuple({**dict(row), "attributes": json.loads(row["attributes"])}
                     for row in db.execute(sql, params))


def bindings_for_term(projection_id, term_id, *, path=STORE):
    with reader(path) as db:
        rows = db.execute(
            "SELECT * FROM native_binding WHERE projection_id=? AND term_id=? ORDER BY dataset,series_id,capture_id",
            (projection_id, term_id),
        )
        return tuple({**dict(row), "selector": json.loads(row["selector"])} for row in rows)


def evidence_rows(evidence_ids, path=STORE):
    if not evidence_ids:
        return ()
    with reader(path) as db:
        rows = db.execute(
            "SELECT * FROM evidence WHERE id IN (" + ",".join("?" for _ in evidence_ids) + ")",
            tuple(evidence_ids),
        )
        return tuple({**dict(row), "content": json.loads(row["content"])} for row in rows)


def current_graph(path=STORE):
    with reader(path) as db:
        row = db.execute("SELECT graph_id FROM active_graph WHERE singleton=1").fetchone()
    return row[0] if row else None
