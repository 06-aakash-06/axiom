"""Configuration for the bounded CPI research path in the local workspace."""
import os
from pathlib import Path
import stat

from src.axiom.cpi_analytics import CpiAnalyticalEngine
from src.axiom.research_coordinator import Coordinator
from src.axiom.research_gate import CompletionGate
from src.axiom.research_jobs import ResearchJobs
from src.axiom.research_process import IsolatedAnalyticalExecutor
from src.axiom.quantitative_verifier import QuantitativePlanVerifier
from src.axiom.semantic_catalogue import SemanticCatalogue
from src.axiom.semantic_planner import SemanticPlanner
from src.axiom.semantic_providers import local_ollama_provider, recommended_groq_provider

SOURCE_POLICY = {
    'gov.in': 'official', 'nic.in': 'official', 'rbi.org.in': 'official',
    'icar.org.in': 'official', 'imd.gov.in': 'official',
    'mospi.gov.in': 'official', 'niti.gov.in': 'official',
    'kseb.in': 'official', 'iocl.com': 'official', 'bharatpetroleum.in': 'official',
    'tnau.ac.in': 'research', 'worldbank.org': 'research', 'fao.org': 'research',
    'thehindu.com': 'reporting', 'indianexpress.com': 'reporting',
    'newindianexpress.com': 'reporting', 'timesofindia.indiatimes.com': 'reporting',
    'dtnext.in': 'reporting', 'onmanorama.com': 'reporting',
}


class UnavailableExternal:
    def search(self, request, *, budget):
        raise ValueError('External research provider is not configured.')


def _load_groq_key():
    if os.environ.get('GROQ_API_KEY'):
        return
    try:
        path = Path.home() / '.config/axiom/groq.key'
        if path.is_symlink() or not path.is_file():
            return
        info = path.stat()
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
            return
        key = path.read_text(encoding='utf-8').strip()
    except OSError:
        return
    if key and '\n' not in key and '\r' not in key:
        os.environ['GROQ_API_KEY'] = key


from src.axiom.research_workspace import ResearchEngine


class _CpiOnlyCatalogue:
    """Authorized MoSPI Category A CPI-only catalogue facade (never touches economic.sqlite)."""

    def __init__(self):
        from src.axiom.economic_catalogue import EconomicCatalogue
        self._inner = EconomicCatalogue()

    def datasets(self):
        return tuple(info for info in self._inner.datasets() if info.id == 'cpi')

    def captures(self, dataset):
        if dataset != 'cpi':
            raise ValueError('Non-CPI datasets are disabled in CPI-only mode.')
        return self._inner.captures('cpi')

    def _cpi_series(self, scope, limit, offset, *, search=None):
        return self._inner._cpi_series(scope, limit, offset, search=search)

    def _retrieve(self, series, period, capture):
        if series.dataset != 'cpi':
            raise ValueError('Non-CPI datasets are disabled in CPI-only mode.')
        return self._inner._retrieve(series, period, capture)

    def _artifact_locator(self, *args, **kwargs):
        return self._inner._artifact_locator(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._inner, name)


class _CpiOnlyEngine(ResearchEngine):
    """ResearchEngine restricted strictly to MoSPI Category A CPI."""

    def __init__(self):
        super().__init__(catalogue=_CpiOnlyCatalogue())

    def bindings(self, dataset):
        if dataset != 'cpi':
            raise ValueError('Non-CPI datasets are disabled in CPI-only mode.')
        return super().bindings('cpi')

    def structured(self, payload):
        if isinstance(payload, dict):
            operands = payload.get('operands', [])
            if isinstance(operands, list) and any(
                isinstance(op, dict) and op.get('dataset') != 'cpi' for op in operands
            ):
                raise ValueError('Non-CPI datasets are disabled in CPI-only mode.')
        return super().structured(payload)

    def interpret(self, question):
        plan = super().interpret(question)
        if any(dataset != 'cpi' for dataset in plan.datasets):
            raise ValueError('Non-CPI datasets are disabled in CPI-only mode.')
        return plan


def make_research_jobs():
    cpi_only = os.environ.get('AXIOM_CPI_ONLY', '').strip() in {'1', 'true', 'yes'}
    try:
        catalogue = SemanticCatalogue.from_read_only_store()
        provider_name = os.environ.get('AXIOM_CPI_PROVIDER', 'groq')
        if provider_name == 'groq':
            _load_groq_key()
            provider = recommended_groq_provider()
        elif provider_name == 'ollama':
            provider = local_ollama_provider(os.environ.get('AXIOM_CPI_MODEL', 'qwen2.5:7b-instruct-q4_K_M'))
        else:
            raise ValueError('Unknown CPI model provider.')
        tavily = os.environ.get('TAVILY_API_KEY')
        if tavily:
            from src.axiom.research_web import WebResearch
            runtime = Path(os.environ.get('AXIOM_RUNTIME_ROOT', '.axiom'))
            external = WebResearch(tavily_key=tavily, source_types=SOURCE_POLICY,
                                   evidence_root=os.environ.get('AXIOM_EVIDENCE_ROOT', str(runtime / 'external-evidence')))
        else:
            external = UnavailableExternal()
        coordinator = Coordinator(IsolatedAnalyticalExecutor(CpiAnalyticalEngine()), external,
                                  CompletionGate(QuantitativePlanVerifier()))
        engine = _CpiOnlyEngine() if cpi_only else None
        return ResearchJobs(engine=engine, coordinator=coordinator, planner=SemanticPlanner(provider),
                            catalogue_view=catalogue, anchor=catalogue.periods()[-1],
                            require_cpi_planner=True)
    except (OSError, ValueError, IndexError):
        # Preserve non-CPI compatibility while refusing a silent CPI fallback.
        return ResearchJobs(engine=_CpiOnlyEngine() if cpi_only else None, require_cpi_planner=True)
