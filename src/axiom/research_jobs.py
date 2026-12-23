"""Local job lifecycle, actual execution events and explicit confirmation."""
from dataclasses import asdict
import json
import logging
import re
from threading import Lock, Thread
from time import monotonic
from uuid import uuid4
from urllib.parse import urlsplit, urlunsplit

from src.axiom.data import QueryError
from src.axiom.datasets import CoverageError
from src.axiom.research_workspace import Clarification, ResearchEngine, Unsupported, date_tokens
from src.discovery.model import Ollama
from src.axiom.analytical_contracts import Budget, PlanV1, Clarification as ContractClarification, Unsupported as ContractUnsupported

MODEL = 'qwen2.5:7b-instruct-q4_K_M'
LOGGER = logging.getLogger(__name__)


class ResearchJobs:
    def __init__(self, engine=None, *, coordinator=None, planner=None, catalogue_view=None, anchor=None,
                 require_cpi_planner=False):
        self.engine = engine or ResearchEngine()
        self.coordinator = coordinator
        self.planner = planner
        self.catalogue_view = catalogue_view
        self.anchor = anchor
        self.require_cpi_planner = require_cpi_planner
        self.jobs = {}
        self.pending = {}
        self.active = None
        self.lock = Lock()
        self.worker = None
        self.model_calls = 0

    def submit(self, payload):
        if not isinstance(payload, dict):
            raise ValueError('Expected a JSON request.')
        mode = payload.get('mode')
        fields = {'natural': {'mode', 'question'}, 'model': {'mode', 'question'},
                  'structured': {'mode', 'question', 'plan'}, 'confirm': {'mode', 'id'}}
        if not isinstance(mode, str) or mode not in fields or set(payload) != fields[mode]:
            raise ValueError('Invalid investigation request.')
        with self.lock:
            if self.active:
                raise RuntimeError('An investigation is active. Wait for it to finish.')
            parent = None
            if mode == 'confirm':
                identity = payload['id']
                if not isinstance(identity, str) or identity not in self.pending:
                    raise ValueError('The pending plan is unavailable.')
                parent = self.jobs[identity]
                question = parent['question']
                plan = self.pending.pop(identity)
            else:
                if mode == 'model' and self.model_calls >= 40:
                    raise RuntimeError('The local model budget is exhausted for this application session.')
                question = payload['question']
                if not isinstance(question, str) or not question.strip() or len(question) > 600:
                    raise ValueError('Enter a question of 1–600 characters.')
                plan = None
            identity = uuid4().hex
            if len(self.jobs) >= 24:
                evicted = next(iter(self.jobs))
                self.jobs.pop(evicted)
                self.pending.pop(evicted, None)
            job = {'id': identity, 'question': question, 'status': 'running', 'mode': mode,
                   'events': [], 'model_calls': 0, 'parent': parent['id'] if parent else None}
            if parent:
                job['model_calls'] = parent['model_calls']
                job['events'] = parent['events'].copy()
            self.jobs[identity] = job
            self.active = identity
            self.worker = Thread(target=self.run, args=(job, payload, plan), daemon=True)
            self.worker.start()
            return identity

    def get(self, identity):
        with self.lock:
            return json.loads(json.dumps(self.jobs[identity], allow_nan=False))

    def run(self, job, payload, plan):
        started = monotonic()
        state = {}

        def emit(stage, detail):
            with self.lock:
                job['events'].append({'stage': stage, 'elapsed_ms': round((monotonic() - started) * 1000),
                                      'detail': detail})

        try:
            mode = job['mode']
            emit('Interpreting question', {'mode': mode})
            if mode == 'model':
                if self.planner:
                    result = self.propose_v1(job, emit)
                elif self.require_cpi_planner:
                    raise ContractClarification('The semantic CPI planner is unavailable; configure the data and model provider.')
                else:
                    result = self.propose(job, emit)
            else:
                if mode == 'natural':
                    # Keep explicitly named non-CPI datasets on the compatibility route.
                    non_cpi = re.search(r'\b(?:wpi|ppac|des|agricultural statistics)\b', job['question'], re.I)
                    if self.planner and not non_cpi:
                        result = self.propose_v1(job, emit)
                        plan = None
                    elif self.require_cpi_planner and not non_cpi:
                        raise ContractClarification('The semantic CPI planner is unavailable; configure the data and model provider.')
                    else:
                        plan = self.engine.interpret(job['question'])
                elif mode == 'structured':
                    raw = payload['plan']
                    plan = PlanV1.from_dict(raw) if isinstance(raw, dict) and 'schema_version' in raw else self.engine.structured(raw)
                if mode == 'natural' and plan is None:
                    pass
                elif isinstance(plan, PlanV1):
                    if self.coordinator is None:
                        raise ContractUnsupported('The analytical coordinator is not configured.')
                    result = self.coordinator.run(plan, budget=Budget(), emit=emit).to_dict()
                    for receipt in result.get('receipts', []):
                        if isinstance(receipt.get('locator'), dict):
                            receipt['locator'].pop('raw_path', None)
                        if receipt.get('source_uri'):
                            url = urlsplit(receipt['source_uri'])
                            receipt['source_uri'] = urlunsplit((url.scheme, url.netloc, url.path, '', ''))
                else:
                    result = self.engine.execute(plan, emit, state=state)
        except ContractClarification as error:
            result = {'status': 'clarification', 'answer': str(error), 'choices': error.choices}
        except ContractUnsupported as error:
            result = {'status': 'unsupported', 'answer': str(error)}
        except Clarification as error:
            result = {'status': 'clarification', 'answer': str(error), 'choices': error.choices}
        except (Unsupported, CoverageError) as error:
            result = state | {'status': 'unsupported', 'answer': str(error)}
        except (QueryError, ValueError) as error:
            LOGGER.warning('Research request %s did not complete: %s', job['id'], error)
            result = state | {'status': 'failed', 'answer': str(error)}
        except Exception as error:
            LOGGER.exception('Research request %s failed', job['id'])
            result = state | {'status': 'partial' if state.get('observations') else 'failed',
                              'answer': f'Research execution stopped ({type(error).__name__}).',
                              'unresolved': [*state.get('unresolved', []), 'Execution or source verification interrupted.']}
        emit('Investigation finished', {'status': result['status']})
        with self.lock:
            job.update(status=result['status'], result=result,
                       elapsed_ms=round((monotonic() - started) * 1000))
            self.active = None

    def propose_v1(self, job, emit):
        if self.catalogue_view is None or not self.anchor:
            return {'status': 'clarification', 'answer': 'Planner catalogue or capture anchor is unavailable.'}
        proposal = self.planner.propose(job['question'], self.catalogue_view, self.anchor, Budget())
        with self.lock:
            self.model_calls += proposal.model_calls
            job['model_calls'] += proposal.model_calls
        emit('Planner proposal', {'model_calls': proposal.model_calls, 'repair_attempted': proposal.repair_attempted,
                                  'trace': list(proposal.trace)})
        if proposal.proposal is None:
            error = proposal.error or 'unknown_planner_failure'
            rate_limited = any(event.get('http_status') == 429 for event in proposal.trace)
            if error == 'provider_unavailable' and rate_limited:
                error = 'provider_rate_limited'
            messages = {
                'provider_unavailable': 'The configured planning provider is unavailable. Retry later or use structured scope.',
                'provider_rate_limited': 'The planning provider reported a quota or rate limit. Retry after the provider reset or use structured scope.',
                'invalid_structured_proposal': 'The planning provider returned an invalid or ungrounded proposal. Retry or use structured scope.',
                'budget_exceeded': 'The planning request exceeded its configured budget. Narrow the request or use structured scope.',
                'model_call_budget_exhausted': 'The planning model-call budget was exhausted. Retry or use structured scope.',
            }
            return {'status': 'failed', 'error_code': error if error in messages else 'unknown_planner_failure',
                    'answer': messages.get(error, 'The planner could not complete. Retry or use structured scope.')}
        if callable(getattr(self.planner, 'bind_detailed', None)):
            binding = self.planner.bind_detailed(proposal.proposal, self.catalogue_view)
            emit('Deterministic binding', {'trace': list(binding.trace)})
            bound = binding.result
        else:
            bound = self.planner.bind(proposal.proposal, self.catalogue_view)
        if isinstance(bound, ContractClarification):
            raise bound
        if isinstance(bound, ContractUnsupported):
            raise bound
        if not isinstance(bound, PlanV1):
            raise ValueError('Planner did not return a validated plan.')
        with self.lock:
            self.pending[job['id']] = bound
        return {'status': 'confirmation', 'answer': 'Review the validated plan and assumptions before executing.',
                'proposal': json.dumps(bound.to_dict(), ensure_ascii=False), 'plan_v1': bound.to_dict()}

    def propose(self, job, emit):
        schema = {'type': 'object', 'required': ['question'], 'additionalProperties': False,
                  'properties': {'question': {'type': 'string', 'maxLength': 600}}}
        prompt = (
            'Restate the research question in plain English using the same requested operation, entities, '
            'geographies, periods, statistical measures and constraints. Keep publisher-defined names. '
            'Do not assume missing scope or introduce numbers, answers or facts. Recognized dataset names '
            'are CPI, WPI, PPAC, DES #85, DES #86 and Agricultural Statistics. '
            'Return only the requested JSON object. Input: ' + json.dumps(job['question'])
        )
        emit('Requesting local model interpretation', {'model': MODEL, 'max_output_tokens': 180})
        started = monotonic()
        with self.lock:
            job['model_calls'] += 1
            self.model_calls += 1
        try:
            call = Ollama(MODEL, timeout=45).propose(prompt, schema)
        except (OSError, ValueError, KeyError) as error:
            emit('Model unavailable', {'type': type(error).__name__, 'call_ms': round((monotonic() - started)*1000)})
            return {'status': 'clarification', 'answer': 'Local model unavailable. Edit the question or use structured scope.'}
        emit('Model returned an interpretation', asdict(call))
        if call.done is not True or call.finish_reason != 'stop':
            raise Clarification('The model returned an incomplete interpretation.')
        proposal = json.loads(call.response)
        if (not isinstance(proposal, dict) or set(proposal) != {'question'}
                or not isinstance(proposal['question'], str) or not 1 <= len(proposal['question']) <= 600):
            raise Clarification('The model returned an invalid interpretation.')
        restatement = proposal['question']
        if set(date_tokens(restatement)) != set(date_tokens(job['question'])):
            raise Clarification('The model changed or introduced a date. Use structured scope or edit your question.')
        plan = self.engine.interpret(restatement)
        emit('Model scope resolved', {'operation': plan.operation, 'datasets': plan.datasets, 'periods': plan.periods,
                                     'operands': [self.engine.descriptor(b) for b in plan.bindings]})
        with self.lock:
            self.pending[job['id']] = plan
        return {'status': 'confirmation', 'answer': 'Review this interpretation before executing it.',
                'proposal': restatement}
