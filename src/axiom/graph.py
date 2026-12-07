"""Small evidence graph for mechanism traversal and rule/version lineage."""
from collections import deque
from contextlib import closing

from src.axiom.data import publication
from src.discovery.fixtures import connect


def traverse(start,end):
    rbi=publication("rbi_pass_through.html")
    ppac=publication("ppac_october.pdf")
    method=publication("methodology.pdf",60)
    edges=[
      {"from":"crude_oil","to":"domestic_fuel","type":"document_supported_mechanism",
       "evidence":[rbi,ppac],"missing":["aligned INR landed exposure","household pump price panel","tax and price-policy controls"]},
      {"from":"domestic_fuel","to":"transport_cost","type":"document_supported_mechanism",
       "evidence":[rbi],"missing":["continuous comparable national road-freight cost series","route and fuel exposure weights"]},
      {"from":"transport_cost","to":"headline_inflation","type":"unverified_event_effect",
       "evidence":[rbi],"missing":["event-level identification and confounder strategy","lagged downstream retail-price transmission"]},
      {"from":"transport_division","to":"headline_inflation","type":"mathematical_accounting",
       "evidence":[method],"missing":[]},
      {"from":"transport_division","to":"general_cpi","type":"category_hierarchy","evidence":[method],"missing":[]},
    ]
    todo=deque([(start,[])])
    seen=set()
    while todo:
        node,path=todo.popleft()
        if node==end:
            gaps=list(dict.fromkeys(x for step in path for x in step["missing"]))
            return {"path":path,"missing_evidence":gaps,"estimate":None,
                    "status":"abstain_event_effect" if gaps else "documented_relation",
                    "empirical_association_status":"not_estimated_in_this_demo"}
        if node not in seen:
            seen.add(node)
            todo.extend((edge["to"],[*path,edge]) for edge in edges if edge["from"]==node)
    return {"path":[],"status":"no_evidence_path","estimate":None}


def rule_graph(registry):
    events,staged,statuses,active=registry.state()
    edges=[]
    for key,spec in staged.items():
        for concept in (*spec["types"]["inputs"],spec["types"]["output"]):
            edges.append((key,"connects_concept",concept))
        edges.append((key,"dataset","mospi:cpi:2024"))
        for predicate in spec["policy"]["guards"]:
            edges.append((key,"requires",predicate))
        for doc in spec["evidence"]:
            edges.append((key,"cites",doc["url"]))
        edges.append((key,"has_counterexamples",spec["known_counterexamples"]))
        if spec["supersedes_if_approved"]:
            edges.append((key,"supersedes_if_approved",spec["supersedes_if_approved"]))
    for e in events:
        if e["event"]!="stage":
            edges.append((e["rule"],"review_event",e["hash"]))
    with closing(connect()) as db:
        edges.extend((f"cpi:category:{code}","child_of",f"cpi:category:{parent}")
                     for code,parent in db.execute("SELECT code,parent_code FROM category WHERE parent_code IS NOT NULL ORDER BY code"))
    for key,spec in staged.items():
        if spec["operation"]=="contribution":
            edges.append((key,"uses_division_partition_of","cpi:category:GENERAL"))
    edges.append(("transport_division","resolves_to","cpi:category:07"))
    return {"edges":edges,"statuses":statuses,"active":active,"namespace":registry.namespace}
