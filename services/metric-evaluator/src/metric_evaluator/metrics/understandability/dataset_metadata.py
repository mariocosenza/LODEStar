from collections import defaultdict
from collections.abc import Mapping, Sequence

# Vocabulary namespaces
VOID = "http://rdfs.org/ns/void#"
DCAT = "http://www.w3.org/ns/dcat#"
DCT = "http://purl.org/dc/terms/"
DC11 = "http://purl.org/dc/elements/1.1/"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
OWL = "http://www.w3.org/2002/07/owl#"
PROV = "http://www.w3.org/ns/prov#"
CC = "http://creativecommons.org/ns#"
SCHEMA = "https://schema.org/"
SCHEMA_HTTP = "http://schema.org/"

METADATA_CHECKLIST: dict[str, dict[str, frozenset[str]]] = {
    "discovery_and_access": {
        "access_endpoint_or_dump": frozenset({
            f"{VOID}sparqlEndpoint", f"{VOID}dataDump",
            f"{DCAT}accessURL", f"{DCAT}downloadURL", f"{DCAT}endpointURL",
            f"{SCHEMA}distribution", f"{SCHEMA_HTTP}distribution",
        }),
        "uri_space_or_pattern": frozenset({
            f"{VOID}uriSpace", f"{VOID}uriRegexPattern", f"{VOID}rootResource",
        }),
        "vocabularies_declared": frozenset({
            f"{VOID}vocabulary", f"{OWL}imports", f"{DCT}conformsTo",
        }),
        "distribution_format": frozenset({
            f"{VOID}feature", f"{DCAT}mediaType", f"{DCT}format",
            f"{SCHEMA}encodingFormat", f"{SCHEMA_HTTP}encodingFormat",
        }),
    },
    "structural_statistics": {
        "triple_count": frozenset({f"{VOID}triples"}),
        "entity_or_subject_count": frozenset({
            f"{VOID}entities", f"{VOID}distinctSubjects", f"{VOID}distinctObjects",
        }),
        "schema_element_counts": frozenset({f"{VOID}classes", f"{VOID}properties"}),
        "partitions_or_subsets": frozenset({
            f"{VOID}classPartition", f"{VOID}propertyPartition", f"{VOID}subset",
        }),
    },
    "descriptive_metadata": {
        "title": frozenset({
            f"{DCT}title", f"{DC11}title", f"{RDFS}label",
            f"{SCHEMA}name", f"{SCHEMA_HTTP}name",
        }),
        "description": frozenset({
            f"{DCT}description", f"{DC11}description", f"{RDFS}comment",
            f"{SCHEMA}description", f"{SCHEMA_HTTP}description",
        }),
        "themes_or_keywords": frozenset({
            f"{DCAT}theme", f"{DCAT}keyword", f"{DCT}subject",
            f"{SCHEMA}keywords", f"{SCHEMA_HTTP}keywords",
        }),
        "version_or_identifier": frozenset({
            f"{OWL}versionInfo", f"{OWL}versionIRI", f"{DCT}identifier",
            f"{DCAT}version", f"{SCHEMA}version", f"{SCHEMA_HTTP}version",
        }),
    },
    "provenance_and_licensing": {
        "license": frozenset({
            f"{DCT}license", f"{CC}license", f"{DCT}rights",
            f"{SCHEMA}license", f"{SCHEMA_HTTP}license",
        }),
        "creator_or_publisher": frozenset({
            f"{DCT}creator", f"{DCT}publisher", f"{DC11}creator", f"{DC11}publisher",
            f"{PROV}wasAttributedTo", f"{SCHEMA}creator", f"{SCHEMA_HTTP}creator",
            f"{SCHEMA}publisher", f"{SCHEMA_HTTP}publisher",
        }),
        "timestamps": frozenset({
            f"{DCT}created", f"{DCT}issued", f"{DCT}modified",
            f"{PROV}generatedAtTime", f"{SCHEMA}datePublished", f"{SCHEMA}dateModified",
        }),
        "source_or_lineage": frozenset({
            f"{DCT}source", f"{PROV}wasDerivedFrom", f"{PROV}wasGeneratedBy",
        }),
    },
}

VOCAB_PREFIXES = {
    "VoID": VOID,
    "DCAT": DCAT,
    "DCTerms": DCT,
    "PROV-O": PROV,
    "OWL": OWL,
    "Schema.org": SCHEMA,
}


def evaluate_dataset_metadata(data: Mapping) -> dict:
    dataset_nodes = data.get("dataset_nodes", ())
    raw_props = data.get("dataset_properties", ())

    # Collect valid (non-empty) predicates across all dataset/catalog/graph subjects
    present_predicates: set[str] = set()
    by_subject: dict[str, set[str]] = defaultdict(set)

    for subj, pred, _is_iri, has_value in raw_props:
        if has_value:
            present_predicates.add(pred)
            by_subject[subj].add(pred)

    has_explicit_dataset_node = len(dataset_nodes) > 0
    detected_vocabs = sorted(
        name for name, prefix in VOCAB_PREFIXES.items()
        if any(p.startswith(prefix) for p in present_predicates)
        or any(t.startswith(prefix) for _, t, _ in dataset_nodes)
    )

    pillar_scores: dict[str, dict] = {}
    total_criteria = 0
    satisfied_criteria = 0

    for pillar, criteria_map in METADATA_CHECKLIST.items():
        satisfied = []
        missing = []
        for criterion_name, accepted_preds in criteria_map.items():
            total_criteria += 1
            if present_predicates & accepted_preds:
                satisfied_criteria += 1
                satisfied.append(criterion_name)
            else:
                missing.append(criterion_name)

        pillar_pct = round((len(satisfied) / len(criteria_map)) * 100.0, 2)
        pillar_scores[pillar] = {
            "score_pct": pillar_pct,
            "satisfied": satisfied,
            "missing": missing,
        }

    total_criteria += 1
    if has_explicit_dataset_node:
        satisfied_criteria += 1

    overall_score = round((satisfied_criteria / total_criteria) * 100.0, 2)

    return {
        "has_dataset_descriptor": has_explicit_dataset_node,
        "dataset_iris": sorted({d for d, _, _ in dataset_nodes}),
        "dataset_types": sorted({t for _, t, _ in dataset_nodes}),
        "detected_vocabularies": detected_vocabs,
        "overall_completeness_pct": overall_score,
        "satisfied_count": satisfied_criteria,
        "total_criteria": total_criteria,
        "dimensions": pillar_scores,
    }