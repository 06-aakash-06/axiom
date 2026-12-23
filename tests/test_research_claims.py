from dataclasses import replace
from hashlib import sha256
import pytest
from src.axiom.analytical_contracts import ClaimClass, EvidenceType, ExternalEvidence, ExternalRequest
from src.axiom.research_claims import ClaimProposal, ClaimVerifier, synthesize
from src.axiom.research_web import Document


def fixture(text='Canada wheat flour exports increased in 2024 to 500 tonnes.', *, subject='wheat flour exports',
            geography='Canada', start='2024-01', end='2024-12', host='agency.example', published='2025-05-13'):
    request = ExternalRequest(subject, geography, start, end, subject, ('official',))
    doc = Document(f'https://{host}/report', 'Report', 'Agency', published, '2026-01-01T00:00:00+00:00',
                   sha256(text.encode()).hexdigest(), text, 'text/html', text.encode())
    evidence = ExternalEvidence('id:' + host, doc.url, doc.publisher, doc.title, doc.published_at,
        doc.retrieved_at, doc.digest, text, 'unverified', EvidenceType.OFFICIAL, ClaimClass.OBSERVATION, ())
    proposal = ClaimProposal('claim:0:0', 0, evidence.id, text, subject, ClaimClass.OBSERVATION)
    return request, doc, evidence, proposal


def verify(req, doc, evidence, proposal, policy=None):
    return ClaimVerifier().verify(proposal, req, evidence, doc, policy or {'agency.example':'official'})


def test_exact_attributed_claim_validates_independently():
    req, doc, e, p = fixture()
    assert verify(req, doc, e, p).supported
    report = synthesize([req], [[e]], {e.id:doc}, {'agency.example':'official'})
    assert report.complete and report.decisions[0].proposal.citation_id == e.id


def test_wheat_flour_does_not_support_all_wheat_exports():
    req, doc, e, p = fixture(subject='wheat exports')
    decision = verify(req, doc, e, p)
    assert not decision.supported and 'subject_scope' in decision.reasons


def test_mismatched_geography_and_publication_not_event_date():
    req, doc, e, p = fixture(geography='Australia')
    assert 'geography' in verify(req, doc, e, p).reasons
    req, doc, e, p = fixture(text='Canada wheat flour exports increased, published in 2024.', start='2024-01', end='2024-12')
    assert 'event_period' in verify(req, doc, e, p).reasons


def test_rejects_unsupported_causality_and_proposal_paraphrase():
    req, doc, e, p = fixture(text='Canada wheat flour exports increased in 2024 because of lower tariffs.')
    assert 'causal_restraint' in verify(req, doc, e, p).reasons
    req, doc, e, p = fixture()
    altered = replace(p, text='Canada wheat exports increased in 2024 to 500 tonnes.')
    assert 'exact_passage' in verify(req, doc, e, altered).reasons


def test_publication_and_source_identity_are_verified():
    req, doc, e, p = fixture(published=None)
    assert 'publication_date' in verify(req, doc, e, p).reasons
    req, doc, e, p = fixture()
    assert 'source_identity' in verify(req, doc, replace(e, publisher='Other'), p).reasons
    assert 'source_identity' in verify(req, doc, e, p, {'different.example':'official'}).reasons
    assert 'publication_date' in verify(req, replace(doc, published_at='2027-01-01'), replace(e, published_at='2027-01-01'), p).reasons


def test_conflicting_directions_remain_unresolved():
    req, da, a, _ = fixture(host='a.example')
    _, db, b, _ = fixture(text='Canada wheat flour exports decreased in 2024 to 400 tonnes.', host='b.example')
    report = synthesize([req], [[a,b]], {a.id:da,b.id:db}, {'a.example':'official','b.example':'official'})
    assert len(report.conflicts) == 1 and not report.complete
    assert 'conflicting' in report.gaps[0]


def test_any_unsupported_claim_and_causal_question_prevent_completion():
    req, da, a, _ = fixture()
    _, db, b, _ = fixture(text='Canada wheat flour exports rose after 2024 because of tariffs.', host='b.example')
    report = synthesize([req], [[a,b]], {a.id:da,b.id:db}, {'agency.example':'official','b.example':'official'})
    assert not report.complete and any(not d.supported for d in report.decisions)
    req = replace(req, query='What caused wheat flour exports?')
    report = synthesize([req], [[a]], {a.id:da}, {'agency.example':'official'})
    assert not report.complete and any('causal' in gap for gap in report.gaps)


def test_multiple_month_range_and_partial_year_are_not_assumed():
    req, doc, e, p = fixture(text='Canada wheat flour exports increased from 2024-01 to 2024-03.', start='2024-01', end='2024-03')
    assert 'event_period' in verify(req, doc, e, p).reasons


def test_single_month_within_range_is_attributed_but_never_complete():
    req, doc, e, p = fixture(text='Canada wheat flour exports increased in 2024-02 to 500 tonnes.',
                             start='2024-01', end='2024-03')
    decision = verify(req, doc, e, p)
    assert decision.supported and decision.partial_period
    report = synthesize([req], [[e]], {e.id: doc}, {'agency.example': 'official'})
    assert not report.complete and any('only one month' in gap for gap in report.gaps)
    assert not verify(replace(req, period_start='2024-03'), doc, e, p).supported
    assert not verify(replace(req, query='Canada wheat flour exports in 2023'), doc, e, p).supported
    causal = synthesize([replace(req, query='What caused wheat flour exports?')], [[e]],
                        {e.id: doc}, {'agency.example': 'official'})
    assert not causal.complete and any('causal' in gap for gap in causal.gaps)


def test_coordinator_emits_claim_decisions_and_gaps():
    from tests.test_hybrid_stream import Analytics
    from tests.test_analytical_contracts import _sample_plan_dict
    from src.axiom.analytical_contracts import Budget, PlanV1
    from src.axiom.research_coordinator import Coordinator
    req, doc, e, _ = fixture(subject='wheat exports')
    plan = PlanV1.from_dict(_sample_plan_dict(external_requests=[req.to_dict()]))
    class External:
        documents = {e.id:doc}
        source_types = {'agency.example':'official'}
        def search(self, request, *, budget): return [e]
    events = []
    result = Coordinator(Analytics(), External()).run(plan, budget=Budget(), emit=lambda stage, detail: events.append((stage,detail)))
    claim = next(d for stage,d in events if stage == 'Claim verification')
    assert claim['citation_id'] == e.id and not claim['supported'] and 'subject_scope' in claim['unresolved']
    assert any(stage == 'Evidence gap' for stage,_ in events) and result.status == 'partial'


def test_report_heading_is_not_an_assertion():
    req, doc, e, p = fixture(text='Milled wheat and wheat flour produced, Canada and United States, 2024', subject='wheat flour')
    assert 'assertion' in verify(req, doc, e, p).reasons


def test_publication_event_month_does_not_validate_event_scope():
    req, doc, e, p = fixture(text='Canada wheat flour exports rose, published in 2025-05.', start='2025-05', end='2025-05')
    assert 'event_period' in verify(req, doc, e, p).reasons


def test_explicit_query_year_and_unspecified_geography_cannot_be_ignored():
    req, doc, e, p = fixture(text='Canada wheat flour exports increased in 2023 to 500 tonnes.', start=None, end=None)
    req = replace(req, query='Canada wheat flour exports in 2024')
    assert 'event_period' in verify(req, doc, e, p).reasons
    req = replace(req, query='wheat flour exports', geography=None)
    assert 'geography' in verify(req, doc, e, p).reasons


def test_event_cannot_postdate_the_publication():
    req, doc, e, p = fixture(text='Canada wheat flour exports increased in 2026 to 500 tonnes.', start='2026-01', end='2026-12')
    assert 'event_chronology' in verify(req, doc, e, p).reasons


def test_verifier_checks_source_body_independently_of_extracted_text():
    req, doc, e, p = fixture()
    forged = replace(doc, body=b'Different source contents.')
    rejected = verify(req, forged, e, p)
    assert 'source_identity' in rejected.reasons and 'source_text_integrity' in rejected.reasons
    pdf = replace(doc, content_type='application/pdf')
    assert 'source_text_integrity' in verify(req, pdf, e, p).reasons


def test_claim_budget_is_bounded_and_reports_unexamined_candidates():
    req, doc, e, _ = fixture()
    items = [replace(e, id=f'id:{i}') for i in range(20)]
    report = synthesize([req], [items], {item.id:doc for item in items}, {'agency.example':'official'})
    assert len(report.decisions) == 12 and not report.complete
    assert any('claim limit' in gap for gap in report.gaps)


def test_claim_budget_reserves_capacity_for_later_evidence_requests():
    req, doc, e, _ = fixture()
    groups = [[replace(e, id=f'id:{group}:{item}') for item in range(6)] for group in range(4)]
    records = {item.id: doc for group in groups for item in group}
    report = synthesize([req] * 4, groups, records, {'agency.example': 'official'})
    assert len(report.decisions) == 12
    assert [sum(d.proposal.request_index == i for d in report.decisions) for i in range(4)] == [3, 3, 3, 3]
    assert not report.complete


def test_completion_gate_requires_both_independent_claim_and_analytical_verification():
    from src.axiom.analytical_contracts import PlanV1
    from src.axiom.research_gate import CompletionGate
    from tests.test_hybrid_stream import result
    from tests.test_analytical_contracts import _sample_plan_dict
    req, doc, e, _ = fixture()
    plan = PlanV1.from_dict(_sample_plan_dict(external_requests=[req.to_dict()]))
    report = synthesize([req], [[e]], {e.id:doc}, {'agency.example':'official'})
    class Verifier:
        def verify(self, plan, results): return {'native_scope_bound','complete_relevant_coverage','publisher_source_replay'}
    gate = CompletionGate(Verifier())
    assert gate.evaluate(plan, [result()], [e]).status == 'partial'
    assert gate.evaluate(plan, [result()], [e], claim_report=report).status == 'answered'


def test_pdf_claim_is_checked_with_separate_bounded_extraction():
    from src.axiom.research_web import extract_pdf
    text = 'Canada wheat flour exports increased in 2024 to 500 tonnes.'
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    content = b'BT /F1 12 Tf 72 720 Td (' + text.encode() + b') Tj ET'
    objects.append(b'<< /Length ' + str(len(content)).encode() + b' >>\nstream\n' + content + b'\nendstream')
    body = b'%PDF-1.4\n'
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(body))
        body += str(number).encode() + b' 0 obj\n' + obj + b'\nendobj\n'
    xref = len(body)
    body += b'xref\n0 6\n0000000000 65535 f \n' + b''.join(f'{offset:010d} 00000 n \n'.encode() for offset in offsets[1:])
    body += b'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n' + str(xref).encode() + b'\n%%EOF\n'
    req, doc, e, p = fixture(text=text)
    doc = replace(doc, body=body, digest=sha256(body).hexdigest(), content_type='application/pdf')
    e = replace(e, content_sha256=doc.digest)
    verifier = ClaimVerifier(pdf_extractor=lambda d: extract_pdf(d.body, 4))
    assert verifier.verify(p, req, e, doc, {'agency.example':'official'}).supported
    assert 'source_text_integrity' in verify(req, doc, e, p).reasons


def test_frozen_budget_and_claim_ceilings_cannot_be_raised():
    from src.axiom.analytical_contracts import Budget, BudgetExceeded
    from src.axiom.research_web import IsolatedFetcher
    with pytest.raises(BudgetExceeded): IsolatedFetcher(Budget(max_searches=7))
    with pytest.raises(ValueError): synthesize([], [], {}, {}, max_claims=13)


def test_legacy_crossref_cannot_use_an_unisolated_client():
    from src.axiom.analytical_contracts import Budget
    from src.axiom.external_research import CrossrefResearch, RetrievalError
    crossref = CrossrefResearch()
    crossref.client = object()
    req = ExternalRequest('research', None, None, None, 'research', ('research',))
    with pytest.raises(RetrievalError, match='isolated'): crossref.search(req, budget=Budget())


def test_gate_rejects_claim_report_for_missing_citation():
    from src.axiom.analytical_contracts import PlanV1
    from src.axiom.research_gate import CompletionGate
    from tests.test_hybrid_stream import result
    from tests.test_analytical_contracts import _sample_plan_dict
    req, doc, e, _ = fixture()
    plan = PlanV1.from_dict(_sample_plan_dict(external_requests=[req.to_dict()]))
    report = synthesize([req], [[e]], {e.id:doc}, {'agency.example':'official'})
    class Verifier:
        def verify(self, plan, results): return {'native_scope_bound','complete_relevant_coverage','publisher_source_replay'}
    assert CompletionGate(Verifier()).evaluate(plan, [result()], [], claim_report=report).status == 'partial'


def section_fixture(heading='Fuel prices in Kerala during September 2026', *, duplicate=False):
    quote='Fuel prices increased by four percent.'
    repeated=f'<p>{quote}</p>' if duplicate else ''
    body=f'<html><body><h2>{heading}</h2><p>{quote}</p>{repeated}</body></html>'.encode()
    text=heading+'\n'+quote
    doc=Document('https://agency.example/report','Report','Agency','2026-10-15',
                 '2026-11-01T00:00:00+00:00',sha256(body).hexdigest(),text,'text/html',body)
    request=ExternalRequest('fuel prices in Kerala 2026-09','Kerala','2026-09','2026-09','fuel prices',('official',))
    citation=ExternalEvidence('id:section',doc.url,doc.publisher,doc.title,doc.published_at,doc.retrieved_at,
        doc.digest,quote,'unverified',EvidenceType.OFFICIAL,ClaimClass.OBSERVATION,())
    proposal=ClaimProposal('claim:0:0',0,citation.id,quote,'fuel prices',ClaimClass.OBSERVATION)
    return request,doc,citation,proposal


def test_unique_source_section_can_establish_explicit_geography_and_event_month():
    req,doc,citation,proposal=section_fixture()
    assert verify(req,doc,citation,proposal).supported
    for heading in ('Fuel prices in Tamil Nadu during September 2026',
                    'Fuel prices in Kerala and Tamil Nadu during September 2026',
                    'Fuel prices in Kerala published September 2026'):
        req,doc,citation,proposal=section_fixture(heading)
        assert not verify(req,doc,citation,proposal).supported
    req,doc,citation,proposal=section_fixture(duplicate=True)
    assert not verify(req,doc,citation,proposal).supported


def test_impact_or_drove_request_retains_causal_design_gap():
    req,doc,citation,_=fixture()
    for question in ('What was the socioeconomic impact of wheat flour exports?',
                     'What factors drove wheat flour exports?'):
        report=synthesize([replace(req,query=question)],[[citation]],{citation.id:doc},{'agency.example':'official'})
        assert not report.complete and any('causal attribution' in gap for gap in report.gaps)


def test_weather_subject_accepts_literal_meteorological_observation_without_causal_claim():
    req,doc,e,p=section_fixture('Weather in Kerala during September 2026')
    text='Rainfall increased by four percent.'
    body=f'<html><body><h2>Weather in Kerala during September 2026</h2><p>{text}</p></body></html>'.encode()
    doc=replace(doc,body=body,text='Weather in Kerala during September 2026\n'+text,digest=sha256(body).hexdigest())
    e=replace(e,excerpt=text,content_sha256=doc.digest)
    req=replace(req,query='weather in Kerala 2026-09',evidence_need='weather')
    p=replace(p,text=text,subject='weather')
    assert verify(req,doc,e,p).supported
    altered=replace(p,subject='rainfall')
    assert 'subject_scope' in verify(req,doc,e,altered).reasons
    causal=replace(req,query='What weather factors drove inflation in Kerala 2026-09?')
    report=synthesize([causal],[[e]],{e.id:doc},{'agency.example':'official'})
    assert not report.complete and any('causal attribution' in gap for gap in report.gaps)


def test_single_paragraph_document_title_can_establish_scope_but_not_publication_date():
    req,doc,citation,proposal=section_fixture()
    title='Fuel prices in Kerala during September 2026'
    body=f'<html><head><title>{title}</title></head><body><p>{proposal.text}</p></body></html>'.encode()
    doc=replace(doc,title=title,body=body,digest=sha256(body).hexdigest(),text=title+'\n'+proposal.text)
    citation=replace(citation,title=title,content_sha256=doc.digest)
    assert verify(req,doc,citation,proposal).supported
    extra=body.replace(b'</body>',b'<p>Unrelated statement.</p></body>')
    altered=replace(doc,body=extra,digest=sha256(extra).hexdigest())
    assert not verify(req,altered,replace(citation,content_sha256=altered.digest),proposal).supported
    title2='Fuel prices in Kerala published September 2026'
    dated=f'<html><head><title>{title2}</title></head><body><p>{proposal.text}</p></body></html>'.encode()
    dated_doc=replace(doc,title=title2,body=dated,digest=sha256(dated).hexdigest(),text=title2+'\n'+proposal.text)
    assert not verify(req,dated_doc,replace(citation,title=title2,content_sha256=dated_doc.digest),proposal).supported


def test_explicit_day_dated_event_interval_is_context_only_when_its_scope_differs():
    req, doc, e, p = fixture(
        text='Canada wheat flour exports increased from 01.12.2023 to 10.02.2024.',
        start='2024-01', end='2024-03',
    )
    decision = verify(req, doc, e, p)
    assert decision.supported and decision.partial_period
    assert not verify(replace(req, period_start='2024-03', period_end='2024-06'), doc, e, p).supported
