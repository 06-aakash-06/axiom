"""Append-only local rule review, authenticated by the owning OS account."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import stat
from datetime import datetime,timezone

from src.discovery.fixtures import ROOT
from src.discovery.expressions import parse
from src.axiom.scope import GUARDS

DEFAULT = ROOT / ".axiom" / "reviews.jsonl"


class RegistryError(ValueError):
    pass


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def rule_key(spec):
    return f"{spec['id']}@{spec['version']}"


def validate_spec(spec):
    if spec["operation"] not in ("yoy","contribution","comparison") or spec["approval"]!="pending":
        raise RegistryError("Unsupported proposal")
    if type(spec["version"]) is not int or spec["version"]<1 or not spec["evidence"]:
        raise RegistryError("Invalid version or evidence")
    policy=spec["policy"]
    if policy["precision"] not in ("hundredths","series") or set(policy["guards"])-set(GUARDS):
        raise RegistryError("Unsupported scope policy")
    if spec["operation"]=="yoy":
        # Runtime understands this exact statistical relation and does not trust arbitrary expressions.
        from src.axiom.scope import expressions
        parse(spec["expression"])
        if spec["expression"]!=expressions()["yoy"]:
            raise RegistryError("This release executes only the annual percentage-change relation")
    elif spec["operation"]=="contribution":
        if spec["expression"]!={"formula":"100 * w_i * (I_i,t - I_i,t-12) / sum_j(w_j * I_j,t-12)",
                                "change":"subtract adjacent month contributions"}:
            raise RegistryError("Unsupported contribution")
        if not {"require_children","require_weights","require_hierarchy"}<=set(policy["guards"]):
            raise RegistryError("Contribution lacks required guards")
    elif spec["expression"]!={"formula":"published YoY percent A minus published YoY percent B"}:
        raise RegistryError("Unsupported comparison")


class Registry:
    def __init__(self,path=DEFAULT, *, sandbox=False):
        self.path=Path(path)
        self.sandbox=sandbox
        self.namespace="sandbox" if sandbox else "operational"

    @contextmanager
    def file(self, exclusive=False):
        if exclusive:
            self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        try:
            flags=os.O_NOFOLLOW | (os.O_RDWR | os.O_CREAT if exclusive else os.O_RDONLY)
            descriptor=os.open(self.path,flags,0o600)
        except FileNotFoundError:
            yield None
            return
        with os.fdopen(descriptor,"r+" if exclusive else "r") as file:
            info=os.fstat(file.fileno())
            if info.st_uid!=os.getuid() or info.st_mode&0o077 or not stat.S_ISREG(info.st_mode):
                raise RegistryError("Use a regular, private ledger owned by your OS account")
            fcntl.flock(file.fileno(),fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
            yield file

    def read(self,file):
        events=[]
        staged={}
        statuses={}
        active={}
        for i,line in enumerate(file or (),1):
            event=json.loads(line)
            fields={k:v for k,v in event.items() if k!="hash"}
            if (event["hash"]!=fingerprint(fields) or event["sequence"]!=i
                or event["prev"]!=(events[-1]["hash"] if events else None)
                or event["namespace"]!=self.namespace):
                raise RegistryError("Broken ledger chain or wrong review namespace")
            key=event["rule"]
            kind=event["event"]
            if kind=="stage":
                validate_spec(event["spec"])
                if key in staged or key!=rule_key(event["spec"]):
                    raise RegistryError("Proposal identity conflict")
                staged[key]=event["spec"]
                statuses[key]="pending"
            else:
                if key not in staged or fingerprint(staged[key])!=event["spec_sha256"]:
                    raise RegistryError("Decision proposal hash mismatch")
                spec=staged[key]
                if kind not in ("approve","reject","restore") or (kind=="restore" and statuses[key]!="approved") or (
                        kind!="restore" and statuses[key]!="pending"):
                    raise RegistryError("Invalid review transition")
                if kind in ("approve","restore"):
                    statuses[key]="approved"
                    active[spec["operation"]]=(key,event["hash"])
                else:
                    statuses[key]="rejected"
            events.append(event)
        return events,staged,statuses,active

    def state(self):
        with self.file() as file:
            return self.read(file)

    def append(self, file, events, event):
        event={**event,"sequence":len(events)+1,"prev":events[-1]["hash"] if events else None,
               "namespace":self.namespace,"recorded_at":datetime.now(timezone.utc).isoformat(),
               "reviewer":"simulation fixture" if self.sandbox else pwd.getpwuid(os.getuid()).pw_name}
        event["hash"]=fingerprint(event)
        file.seek(0,os.SEEK_END)
        file.write(json.dumps(event,sort_keys=True)+"\n")
        file.flush()
        os.fsync(file.fileno())
        return event

    def stage(self,specs):
        with self.file(exclusive=True) as file:
            events,staged,_,_=self.read(file)
            for spec in specs:
                validate_spec(spec)
                key=rule_key(spec)
                if key in staged:
                    if fingerprint(staged[key])!=fingerprint(spec):
                        raise RegistryError("Immutable proposal cannot be overwritten")
                    continue
                events.append(self.append(file,events,{"event":"stage","rule":key,"spec":spec}))
                staged[key]=spec

    def decide(self,key,decision,confirm,note):
        if decision not in ("approve","reject","restore") or not str(note).strip():
            raise RegistryError("A review decision and written reason are required")
        with self.file(exclusive=True) as file:
            events,staged,status,_=self.read(file)
            if key not in staged or confirm!=fingerprint(staged[key]):
                raise RegistryError("Review confirmation must match the full proposal digest")
            required="approved" if decision=="restore" else "pending"
            if status[key]!=required:
                raise RegistryError(f"{decision} requires status {required}")
            return self.append(file,events,{"event":decision,"rule":key,"spec_sha256":confirm,"note":note})

    def historical(self,operation,event_hash):
        """Resolve an actual approve or restore event in the authenticated local chain."""
        events,staged,_,_=self.state()
        event=next((e for e in events if e["hash"]==event_hash),None)
        if not event or event["event"] not in ("approve","restore"):
            raise RegistryError("The pinned review event is not an approval or restoration.")
        spec=staged[event["rule"]]
        if spec["operation"]!=operation:
            raise RegistryError("Pinned approval concerns a different operation.")
        return spec,{"mode":self.namespace,"event":event_hash,"spec_sha256":event["spec_sha256"]}

    def resolve(self,operation, *, experimental=False):
        _,staged,statuses,active=self.state()
        if experimental:
            choices=[v for k,v in staged.items() if v["operation"]==operation and statuses[k]!="rejected"]
            if choices:
                spec=max(choices,key=lambda v:v["version"])
                return spec,{"mode":"experimental","event":None,"spec_sha256":fingerprint(spec)}
        elif operation in active:
            key,event=active[operation]
            return staged[key],{"mode":self.namespace,"event":event,"spec_sha256":fingerprint(staged[key])}
        raise RegistryError(f"No reviewed {operation} rule active. Experimental answers require explicit opt-in.")
