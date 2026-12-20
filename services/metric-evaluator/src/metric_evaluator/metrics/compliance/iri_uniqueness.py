from collections import defaultdict
from collections.abc import Mapping, Sequence
from urllib.parse import urlsplit


def evaluate_iri_uniqueness(
    data: Mapping[str, Sequence[Sequence[str]]],
) -> dict[str, int | float]:
    entity_types: dict[str, set[str]] = defaultdict(set)
    for entity, rdf_type in data.get("entities", ()):
        entity_types[entity].add(rdf_type)

    total = len(entity_types)
    if total == 0:
        return {"total": 0, "unique": 0, "duplicates": 0, "score_pct": 100.0}

    duplicates: set[str] = set()

    # 1. Intra-domain equivalence links (owl:sameAs / skos:exactMatch)
    for e1, e2 in data.get("equivalences", ()):
        if urlsplit(e1).netloc == urlsplit(e2).netloc:
            duplicates.update((e1, e2))

    # 2. Same rdf:type signature + identical normalized label
    buckets: dict[tuple[tuple[str, ...], str], set[str]] = defaultdict(set)
    for entity, label in data.get("labels", ()):
        if entity in entity_types and (norm := label.strip()):
            sig = tuple(sorted(entity_types[entity]))
            buckets[(sig, norm)].add(entity)

    for group in buckets.values():
        if len(group) > 1:
            duplicates.update(group)

    duplicates &= entity_types.keys()
    unique = total - len(duplicates)

    return {
        "total": total,
        "unique": unique,
        "duplicates": len(duplicates),
        "score_pct": round((unique / total) * 100.0, 2),
    }