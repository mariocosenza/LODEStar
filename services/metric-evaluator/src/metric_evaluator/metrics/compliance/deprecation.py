from collections.abc import Iterable, Mapping, Sequence


def evaluate_deprecation(
    data: Mapping[str, Sequence],
    external_deprecated_iris: Iterable[str] = (),
) -> dict[str, dict[str, int | float]]:
    deprecated_classes: set[str] = set()
    deprecated_properties: set[str] = set()
    deprecated_resources: set[str] = set(external_deprecated_iris)

    for term, kind in data.get("deprecated_terms", ()):
        deprecated_resources.add(term)
        if kind == "class":
            deprecated_classes.add(term)
        elif kind == "property":
            deprecated_properties.add(term)

    # 1. Subject / Class deprecation check
    all_subjects: set[str] = set()
    affected_subjects: set[str] = set()

    for subj, cls in data.get("used_classes", ()):
        all_subjects.add(subj)
        if (
            subj in deprecated_resources
            or cls in deprecated_classes
            or cls in deprecated_resources
        ):
            affected_subjects.add(subj)

    total_subjects = len(all_subjects)
    clean_subjects = total_subjects - len(affected_subjects)
    class_compliance_pct = (
        100.0 if total_subjects == 0 else round((clean_subjects / total_subjects) * 100.0, 2)
    )

    # 2. Predicate deprecation check (triple-weighted)
    total_triples = 0
    deprecated_triples = 0

    for pred, count in data.get("predicate_counts", ()):
        total_triples += count
        if pred in deprecated_properties or pred in deprecated_resources:
            deprecated_triples += count

    clean_triples = total_triples - deprecated_triples
    prop_compliance_pct = (
        100.0 if total_triples == 0 else round((clean_triples / total_triples) * 100.0, 2)
    )

    return {
        "deprecated_class_or_resource": {
            "total_subjects": total_subjects,
            "affected_subjects": len(affected_subjects),
            "compliance_pct": class_compliance_pct,
        },
        "deprecated_property": {
            "total_triples": total_triples,
            "affected_triples": deprecated_triples,
            "compliance_pct": prop_compliance_pct,
        },
    }