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
    'worldbank.org': 'research', 'fao.org': 'research',
}


class UnavailableExternal:
    def search(self, request, *, budget):
        raise ValueError('External research provider is not configured.')


def _load_groq_key():
    if os.environ.get('GROQ_API_KEY'):
        return
    path = Path.home() / '.config/axiom/groq.key'
    if path.is_symlink() or not path.is_file():
        return
    info = path.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
        return
    key = path.read_text(encoding='utf-8').strip()
    if key and '\n' not in key and '\r' not in key:
        os.environ['GROQ_API_KEY'] = key


class _CpiDatasetInfo:
    id = 'cpi'
    source_url = 'https://www.mospi.gov.in/consumer-price-index'
    grain = 'monthly by category, geography, population, native edition and measure'
    available = True


class _CpiOnlyCatalogue:
    def datasets(self):
        return (_CpiDatasetInfo(),)


class _CpiOnlyEngine:
    """Lightweight engine stub for MoSPI CPI-only hosted mode (no economic.sqlite)."""

    def __init__(self):
        self.catalogue = _CpiOnlyCatalogue()

    def bindings(self, dataset):
        return ()

    def descriptor(self, binding):
        return {}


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
