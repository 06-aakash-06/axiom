"""Check a small RDFLib projection of rule lineage and evidence."""
import json

from rdflib import Graph, Literal, Namespace, RDF, URIRef

from src.discovery.fixtures import OUTPUT, save


def run():
    ontology = json.loads((OUTPUT / "ontology_overlay.json").read_text())
    graph = Graph()
    ax = Namespace("urn:axiom:vocabulary:")
    graph.bind("axiom", ax)

    def node(ident):
        return URIRef("urn:" + ident)

    for rule in ontology["rules"]:
        subject = node(f"{rule['id']}@{rule['version']}")
        graph.add((subject, RDF.type, ax.RuleVersion))
        graph.add((subject, ax.status, Literal(rule["status"])))
        graph.add((subject, ax.approval, Literal(rule["approval"]["state"])))
        for evidence in rule["official_evidence"]:
            graph.add((subject, ax.evidence, URIRef(evidence["url"])))
        earlier = rule["supersedes_if_approved"]
        if earlier:
            graph.add((subject, ax.supersedesIfApproved, node(earlier)))
    serialized = graph.serialize(format="turtle")
    (OUTPUT / "ontology_projection.ttl").write_text(serialized)
    clone = Graph().parse(data=serialized, format="turtle")
    pending = sorted((str(rule), str(previous)) for rule, previous in clone.query("""
        SELECT ?rule ?previous WHERE {
          ?rule axiom:approval "pending_human_review"; axiom:supersedesIfApproved ?previous .
        }"""))
    if len(pending) != 1 or set(graph) != set(clone):
        raise ValueError("Projection round trip or lineage query failed")
    save(OUTPUT / "rdf_projection_check.json", {"triples": len(clone), "round_trip_equal": True,
          "pending_supersession_links": pending, "purpose": "Lineage and evidence lookup only"})
    print(f"{len(clone)} triples, round trip and pending lineage query passed")


if __name__ == "__main__":
    run()
