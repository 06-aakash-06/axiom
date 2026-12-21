"""Replay native observations against captured publisher documents."""
from fractions import Fraction
from pathlib import Path

from src.axiom.data import QueryError
from src.axiom.datasets import Request
from src.axiom.economic_sources import wpi_catalogue
from src.axiom.economic_store import Artifact, extract, reader
from src.discovery.fixtures import ROOT


class SourceReplay:
    """Share reparsed documents only within the current investigation."""

    def __init__(self, catalogue):
        self.catalogue = catalogue
        self.documents = {}
        self.categories = {}
        self.frozen = type(catalogue.frozen)()

    def verify(self, observation):
        series = observation.series
        if series.dataset in {'cpi', 'ppac'}:
            request = Request(series.dataset, series.code, series.geography, observation.period,
                              series.unit, series.frequency, series.population)
            frozen = self.frozen
            if series.dataset == 'cpi':
                replay = frozen.cpi(request, series, native_edition=series.native_edition)
            else:
                # Reopen the PDF authority instead of reusing the extraction cache.
                replay = frozen.fuel(request, series)
            if any(getattr(observation, field) != value for field, value in vars(replay).items()):
                raise QueryError('Native observation did not match source replay.')
            return 'publisher_source_replayed'

        key = observation.capture_id, observation.source.path
        if key not in self.documents:
            with reader(self.catalogue.path) as db:
                entries = db.execute('SELECT path,url,digest,retrieved_at,bytes,version FROM artifact '
                                     'WHERE capture_id=?', (observation.capture_id,)).fetchall()
            categories = None
            if series.dataset == 'wpi':
                if observation.capture_id not in self.categories:
                    support, = [row for row in entries if 'getWpiData?' in row['url']]
                    artifact = Artifact('wpi_catalogue', *support)
                    self.categories[observation.capture_id] = wpi_catalogue(self.read(artifact))
                categories = self.categories[observation.capture_id]
            entry, = [row for row in entries if row['path'] == observation.source.path]
            artifact = Artifact(series.dataset, *entry)
            if artifact.sha256 != observation.source.digest or artifact.url != observation.source.url:
                raise QueryError('Publisher source reference did not match the capture.')
            self.documents[key] = {row.locator: row for row in
                                   extract(series.dataset, artifact, self.read(artifact), categories)}
        row = self.documents[key].get(observation.locators[0])
        if (row is None or row.value is None or row.series != series or row.period != observation.period
                or Fraction(row.value) != observation.value or row.fields != observation.source_fields
                or row.publication_status != observation.publication_status):
            raise QueryError('Native identity, status, locator or value did not match source replay.')
        return 'publisher_source_replayed'

    @staticmethod
    def read(artifact):
        path = Path(artifact.path)
        if path.is_absolute() or '..' in path.parts:
            raise QueryError('Invalid publisher source path.')
        # Runtime roots can use links to read-only captured data.
        return Artifact(artifact.dataset, path.name, artifact.url, artifact.sha256,
                        artifact.retrieved_at, artifact.bytes, artifact.version).read((ROOT / path).parent.resolve())
