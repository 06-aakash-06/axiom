"""Local inference with append-only reservations and preserved original responses."""
from dataclasses import asdict
from hashlib import sha256

from src.axiom.semantic_bridge import PRIMARY_MODEL
from src.axiom.semantic_contracts import canonical
from src.axiom.semantic_store import reader, writer
from src.discovery.model import Ollama

LIMITS = {"investigation": 6, "reader": 2, "control": 2, "correction": 2}
TABLE = "investigative_attempt"
DDL = f"""CREATE TABLE IF NOT EXISTS {TABLE} (
    id INTEGER PRIMARY KEY, lane TEXT NOT NULL, slot TEXT NOT NULL UNIQUE,
    request_sha256 TEXT NOT NULL, model TEXT NOT NULL
)"""
OUTCOME_DDL = """CREATE TABLE IF NOT EXISTS investigative_attempt_outcome (
    attempt_id INTEGER PRIMARY KEY REFERENCES investigative_attempt(id),
    response TEXT NOT NULL
)"""


def reserve_attempt(path, lane, slot, request_sha256):
    if lane not in LIMITS:
        raise ValueError("Unknown inference allocation.")
    with writer(path) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(DDL)
        db.execute(OUTCOME_DDL)
        count = db.execute(f"SELECT count(*) FROM {TABLE} WHERE lane=?", (lane,)).fetchone()[0]
        if count >= LIMITS[lane]:
            raise ValueError(f"Inference allocation exhausted: {lane}.")
        if db.execute(f"SELECT 1 FROM {TABLE} WHERE slot=?", (slot,)).fetchone():
            raise ValueError("This inference slot was already reserved.")
        return db.execute(f"INSERT INTO {TABLE}(lane,slot,request_sha256,model) VALUES(?,?,?,?)",
                          (lane, slot, request_sha256, PRIMARY_MODEL)).lastrowid


class LocalInvestigator:
    def __init__(self, path, lane, slot):
        self.path = path
        self.lane = lane
        self.slot = slot

    def propose(self, prompt, schema):
        provider = Ollama(PRIMARY_MODEL, num_ctx=4096, num_predict=448 if schema else 24,
                          temperature=0, seed=719, timeout=120)
        request_hash = sha256(provider.request_bytes(prompt, schema)).hexdigest()
        attempt = reserve_attempt(self.path, self.lane, self.slot, request_hash)
        result = {"status": "transport_failure"}
        try:
            call = provider.propose(prompt, schema)
            result = asdict(call) | {"status": "responded"}
            if call.model_identity != PRIMARY_MODEL or not call.done or call.finish_reason != "stop":
                result["status"] = "incomplete_or_unexpected_model"
                raise ValueError("Inference did not complete normally with the pinned model.")
            return call
        except Exception as error:
            result["error"] = f"{type(error).__name__}: {str(error)[:200]}"
            raise
        finally:
            with writer(self.path) as db:
                db.execute("INSERT INTO investigative_attempt_outcome VALUES (?,?)",
                           (attempt, canonical(result)))


def inference_account(path):
    with reader(path) as db:
        table = db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (TABLE,)).fetchone()
        counts = dict(db.execute(f"SELECT lane,count(*) FROM {TABLE} GROUP BY lane")) if table else {}
    return {lane: {"reserved": counts.get(lane, 0), "limit": limit} for lane, limit in LIMITS.items()}
