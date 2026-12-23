"""Read-only, native CPI metadata view for semantic proposal and binding."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3

from src.axiom.analytical_contracts import CategoryRef, Convention, ContractError
from src.axiom.cpi_conventions import CONVENTIONS


_TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "by", "cpi", "for", "from", "how",
    "in", "index", "inflation", "of", "on", "or", "price", "prices", "rate",
    "the", "to", "what", "which", "with",
}


@dataclass(frozen=True)
class CategoryNode:
    ref: CategoryRef
    label: str
    parent_code: str | None


class SemanticCatalogue:
    """Metadata-only CatalogueView with labels and native parent links.

    The six-method shared protocol is implemented unchanged. Rich metadata is
    available through category_nodes(), node(), and descendants() for Stream A.
    No observation values are read or retained.
    """

    def __init__(
        self,
        *,
        geographies: tuple[str, ...],
        sectors: tuple[str, ...],
        categories: tuple[CategoryNode, ...],
        periods: tuple[str, ...],
        captures: tuple[str, ...],
        conventions: tuple[Convention, ...] | None = None,
    ):
        self._geographies = self._unique_strings(geographies, "geographies")
        self._sectors = self._unique_strings(sectors, "sectors")
        self._periods = self._unique_strings(periods, "periods")
        self._captures = self._unique_strings(captures, "captures")
        self._nodes = tuple(categories)
        if not self._nodes:
            raise ContractError("A semantic catalogue requires native CPI categories.")
        codes = [node.ref.code for node in self._nodes]
        if len(codes) != len(set(codes)):
            raise ContractError("Native category codes must be unique in a semantic catalogue.")
        self._by_code = {node.ref.code: node for node in self._nodes}
        for node in self._nodes:
            if not node.label.strip():
                raise ContractError("Native category labels must be non-empty.")
            if node.parent_code is not None and node.parent_code not in self._by_code:
                raise ContractError(f"Unknown native parent code for {node.ref.code!r}.")
        for code in self._by_code:
            self.ancestors(code)
        self._conventions = tuple(conventions if conventions is not None else CONVENTIONS.values())
        self._label_index = tuple((node, self._normal(node.label)) for node in self._nodes)

    @staticmethod
    def _unique_strings(values: tuple[str, ...], label: str) -> tuple[str, ...]:
        if not isinstance(values, (list, tuple)) or any(not isinstance(v, str) or not v.strip() for v in values):
            raise ContractError(f"SemanticCatalogue.{label} must be a sequence of non-empty strings.")
        result = tuple(values)
        if len(result) != len(set(result)):
            raise ContractError(f"SemanticCatalogue.{label} must not contain duplicates.")
        return result

    @staticmethod
    def _normal(value: str) -> str:
        return " ".join(_TOKEN_RE.findall(value.casefold()))

    @staticmethod
    def _stem(token: str) -> str:
        if len(token) > 4 and token.endswith("ies"):
            return token[:-3] + "y"
        if len(token) > 4 and token.endswith(("sses", "shes", "ches", "xes", "zes")):
            return token[:-2]
        if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            return token[:-1]
        return token

    @classmethod
    def from_read_only_store(cls, path: str | Path | None = None) -> SemanticCatalogue:
        """Load CPI labels, keys, hierarchy, periods, and capture metadata only."""
        if path is None:
            from src.discovery.fixtures import STORE
            store_path = Path(STORE)
        else:
            store_path = Path(path)
        if not store_path.is_file():
            raise FileNotFoundError("The configured CPI catalogue store is unavailable.")
        uri = store_path.resolve().as_uri() + "?mode=ro&immutable=1"
        db = sqlite3.connect(uri, uri=True, timeout=5)
        try:
            categories = tuple(
                CategoryNode(CategoryRef(code, level), label, parent_code)
                for code, label, level, parent_code in db.execute(
                    "SELECT code,label,level,parent_code FROM category ORDER BY code"
                )
            )
            geographies = tuple(row[0] for row in db.execute(
                "SELECT source_label FROM geography WHERE source_label IS NOT NULL ORDER BY geo_id"
            ))
            sectors = tuple(row[0] for row in db.execute(
                "SELECT source_label FROM sector WHERE source_label IS NOT NULL ORDER BY sector_id"
            ))
            periods = tuple(row[0] for row in db.execute(
                "SELECT DISTINCT period FROM observation WHERE base_year=2024 ORDER BY period"
            ))
        finally:
            db.close()

        from src.discovery.fixtures import digest
        capture = "cpi-snapshot:" + digest(store_path)
        return cls(
            geographies=geographies,
            sectors=sectors,
            categories=categories,
            periods=periods,
            captures=(capture,),
        )

    def geographies(self) -> tuple[str, ...]:
        return self._geographies

    def sectors(self) -> tuple[str, ...]:
        return self._sectors

    def categories(self) -> tuple[CategoryRef, ...]:
        return tuple(node.ref for node in self._nodes)

    def periods(self) -> tuple[str, ...]:
        return self._periods

    def captures(self) -> tuple[str, ...]:
        return self._captures

    def conventions(self) -> tuple[Convention, ...]:
        return self._conventions

    def category_nodes(self) -> tuple[CategoryNode, ...]:
        return self._nodes

    def node(self, code: str) -> CategoryNode | None:
        return self._by_code.get(code)

    def descendants(self, code: str, *, include_self: bool = False) -> tuple[CategoryNode, ...]:
        """Traverse parent_code links; reject cycles rather than infer by code prefix."""
        if code not in self._by_code:
            return ()
        result: list[CategoryNode] = []
        frontier = [(code, 0)]
        seen: set[str] = set()
        while frontier:
            parent, depth = frontier.pop(0)
            if parent in seen:
                raise ContractError("The native CPI hierarchy contains a cycle.")
            seen.add(parent)
            if depth > 32:
                raise ContractError("The native CPI hierarchy exceeds the depth guard.")
            children = [node for node in self._nodes if node.parent_code == parent]
            result.extend(children)
            frontier.extend((node.ref.code, depth + 1) for node in children)
        if include_self:
            return (self._by_code[code], *result)
        return tuple(result)

    def ancestors(self, code: str) -> tuple[CategoryNode, ...]:
        node = self._by_code.get(code)
        if node is None:
            return ()
        result: list[CategoryNode] = []
        seen = {code}
        parent = node.parent_code
        while parent is not None:
            if parent in seen:
                raise ContractError("The native CPI hierarchy contains a cycle.")
            seen.add(parent)
            ancestor = self._by_code.get(parent)
            if ancestor is None:
                raise ContractError("The native CPI hierarchy references a missing parent.")
            result.append(ancestor)
            parent = ancestor.parent_code
            if len(result) > 128:
                raise ContractError("The native CPI hierarchy exceeds the depth guard.")
        return tuple(result)

    def resolve_category(self, text: str) -> tuple[CategoryNode, ...]:
        """Resolve a category phrase and preserve competing native identities."""
        exact = self._by_code.get(text.strip())
        if exact is not None:
            return (exact,)
        phrase = self._normal(text)
        if not phrase:
            return ()
        labels = tuple(node for node, label in self._label_index if label == phrase)
        if labels:
            return labels
        if match := tuple(node for node, label in self._label_index
                          if self._category_words(label) == self._category_words(phrase)):
            return match
        return tuple(node for node, _ in self._label_index
                     if self._short_label(node.label) == self._category_words(phrase))

    @classmethod
    def _category_words(cls, text):
        return tuple(cls._stem(word) for word in cls._normal(text).split())

    @classmethod
    def _short_label(cls, label):
        # Publishers place alternative descriptions and qualifiers after a comma.
        # Coordinated labels retain all terms unless a curated alias handles them.
        if label in {'Food and beverages', 'Cereals and cereal products'}:
            return cls._category_words(label.split()[0])
        return cls._category_words(label.split(',', 1)[0]) if ',' in label else ()

    def category_mentions(self, text: str) -> tuple[CategoryNode, ...]:
        """Find complete native labels or explicit label abbreviations in prose."""
        words = ' ' + ' '.join(self._category_words(text)) + ' '
        mentions = []
        for node, label in self._label_index:
            for parts in (self._category_words(label), self._short_label(node.label)):
                if parts and (' ' + ' '.join(parts) + ' ') in words:
                    mentions.append(node)
                    break
        return tuple(mentions)

    def model_category_view(self, query: str, *, limit: int = 400) -> tuple[dict[str, str | None], ...]:
        """Return a relevance-bounded label/hierarchy view with no observations."""
        if type(limit) is not int or not 1 <= limit <= 400:
            raise ContractError("model category view limit must be from 1 to 400.")
        nodes = self._nodes
        if len(nodes) <= limit:
            chosen = list(nodes)
        else:
            plausible = list(self.category_mentions(query))
            query_stems = {self._stem(t) for t in _TOKEN_RE.findall(self._normal(query)) if t not in _STOP_WORDS}
            if query_stems:
                seen_plausible = {node.ref.code for node in plausible}
                for node, label in self._label_index:
                    if node.ref.code in seen_plausible or node.ref.level == "item":
                        continue
                    label_stems = {self._stem(t) for t in _TOKEN_RE.findall(label) if t not in _STOP_WORDS}
                    if query_stems & label_stems:
                        plausible.append(node)
                        seen_plausible.add(node.ref.code)
            selected = {node.ref.code for node in plausible}
            for node in plausible:
                selected.update(item.ref.code for item in self.ancestors(node.ref.code))
                if node.ref.level in {"class", "sub_class"}:
                    selected.update(item.ref.code for item in self.descendants(node.ref.code))
            broad = [node for node in nodes if node.ref.level in {"general", "division", "group"}]
            for node in broad:
                if len(selected) >= limit:
                    break
                selected.add(node.ref.code)
            if len(selected) > limit:
                priority = {node.ref.code for node in plausible} | {
                    item.ref.code for node in plausible for item in self.ancestors(node.ref.code)
                }
                for node in broad:
                    if len(priority) >= limit:
                        break
                    priority.add(node.ref.code)
                selected = priority
            # Preserve relevance order before enforcing the hard limit. Catalogue
            # order alone can discard all late matching categories on overflow.
            ordered = list(plausible)
            ordered.extend(parent for node in plausible for parent in self.ancestors(node.ref.code))
            ordered.extend(node for node in nodes if node.ref.code in selected)
            seen = set()
            chosen = []
            for node in ordered:
                if node.ref.code not in seen:
                    chosen.append(node)
                    seen.add(node.ref.code)
                if len(chosen) == limit:
                    break
        labels = {node.ref.code: node.label for node in nodes}
        return tuple({
            "code": node.ref.code,
            "level": node.ref.level,
            "label": node.label,
            "parent_code": node.parent_code,
            "parent_label": labels.get(node.parent_code),
        } for node in chosen[:limit])
