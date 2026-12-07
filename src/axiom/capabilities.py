"""Operational tool directory computed from the active reviewed rules."""
from dataclasses import dataclass, asdict

from src.axiom.registry import RegistryError, rule_key


@dataclass(frozen=True)
class Capability:
    description: str
    inputs: tuple[str, ...]
    output: str
    evidence: tuple[str, ...]
    series: tuple[str, ...] = ("Current","Back")
    requires: tuple[str, ...] = ()
    limitations: str = ""


TOOLS={
 "fact":Capability("Read one published index or YoY rate",("period","geography","sector","category","measure","series"),
   "official index points or YoY percent",("source row","edition if requested"),limitations="Missing cell or archived edition."),
 "revision":Capability("Compare first and final editions",("period","geography","sector","category","measure"),
   "two as-issued statistics and final-minus-first",("both publication editions",),("Current",),limitations="Both archived editions required."),
 "contrast":Capability("Compare two compatible published YoY rates",("two contexts","same measure"),
   "percentage-point difference",("two rows","reviewed comparison"),requires=("comparison",),
   limitations="One varying dimension, or same scope at two periods."),
 "yoy":Capability("Reconcile a published annual rate against index levels",("period","context","12-month lag"),
   "published rate, approximate calculation and interval",("two rows","approved precision contract"),
   requires=("yoy",),limitations="Positive matched indices and supported publication precision required."),
 "contribution":Capability("Estimate a division’s contribution to the YoY rate",("period","scope","division"),
   "percentage points",("two complete weighted partitions","methodology"),("Current",),("contribution",),
   "Fixed positive weights closing to the parent."),
 "contribution_change":Capability("Compute the change between adjacent monthly YoY contributions",("period","scope","division"),
   "percentage points",("four complete weighted partitions","methodology"),("Current",),("contribution",),
   "Distinct year-ago denominators; fixed weights."),
 "partition_gap":Capability("Account for a same-month cross-scope YoY gap across all divisions",("period","two compatible scopes"),
   "twelve signed percentage-point terms and rounding residual",("summed complete partitions","headline contrast"),
   ("Current",),("comparison","contribution"),"An accounting decomposition, dependent on published rounded levels."),
 "food_pair":Capability("Read CFPI and a requested food division or group separately",("period","national sector"),
   "two distinct published rates, optionally index levels",("archive and CPI source row","definition"),
   ("Current",),limitations="Match geography and sector; definitions differ."),
 "sectors":Capability("Return a compact table of matched national sectors",("period","sectors","measure"),
   "multiple sourced official values",("one source row per measure and sector",)),
 "concept":Capability("Follow category ancestors from the catalogue",("category",),"category hierarchy",("publication methodology",)),
 "rule":Capability("Inspect active rule, predecessor and supporting evidence",("rule operation",),"review lineage",("ledger","official methods")),
 "availability":Capability("Inspect available archived original/final CPI editions",("period","geography","sector","category"),
   "edition availability",("edition index in pinned dataset",),("Current",)),
 "mechanism":Capability("Traverse the oil, fuel, transport and CPI mechanism",("mechanism",),
   "documented pathways and missing evidence",("RBI and PPAC archive",),limitations="No event-specific causal estimate."),
 "verify":Capability("Replay a stored numerical claim",("claim reference","verification mode"),
   "verified or rejected",("pinned sources","review event")),
}


def describe(registry,name,series="Current"):
    definition=TOOLS[name]
    rules={}
    blockers=[]
    if series not in definition.series:
        blockers.append(f"{name} has no {series} contract")
    for operation in definition.requires:
        try:
            spec,_=registry.resolve(operation)
            rules[operation]=rule_key(spec)
            if spec["policy"]["reject"] or series in spec["policy"]["exclude"]:
                blockers.append(f"{rules[operation]} excludes {series}")
        except RegistryError as error:
            blockers.append(str(error))
    return {**asdict(definition),"operation":name,"available":not blockers,
            "active_rules":rules,"blocked_because":blockers,
            "metadata":["base year","series","measure","reference period","geography","sector","category","vintage"]}
