from functools import lru_cache
from pathlib import Path
from pyoxigraph import parse, RdfFormat, Store

QUERIES_DIR = Path(__file__).parent / "queries"


@lru_cache(maxsize=None)
def load_query(relative_path: str) -> str:
    return (QUERIES_DIR / relative_path).read_text(encoding="utf-8")


def extract_iri_uniqueness_inputs(store: Store) -> dict[str, list[list[str]]]:
    base = "compliance/iri_uniqueness"
    return {
        "entities": [
            [r["entity"].value, r["type"].value]
            for r in store.query(load_query(f"{base}/entities.rq"))
        ],
        "equivalences": [
            [r["e1"].value, r["e2"].value]
            for r in store.query(load_query(f"{base}/equivalences.rq"))
        ],
        "labels": [
            [r["entity"].value, r["label"].value]
            for r in store.query(load_query(f"{base}/labels.rq"))
        ],
    }


def extract_deprecation_inputs(store: Store) -> dict[str, list]:
    base = "consistency/deprecation"
    return {
        "used_classes": [
            [r["subject"].value, r["class"].value]
            for r in store.query(load_query(f"{base}/used_classes.rq"))
        ],
        "predicate_counts": [
            [r["predicate"].value, int(r["tripleCount"].value)]
            for r in store.query(load_query(f"{base}/predicate_counts.rq"))
        ],
        "deprecated_terms": [
            [r["term"].value, r["kind"].value]
            for r in store.query(load_query(f"{base}/deprecated_terms.rq"))
        ],
    }


def extract_dataset_metadata_inputs(store: Store) -> dict:
    base = "understandability/dataset_metadata"
    stats_row = next(iter(store.query(load_query(f"{base}/graph_statistics.rq"))), None)

    return {
        "dataset_nodes": [
            [r["dataset"].value, r["datasetType"].value, r["graph"].value]
            for r in store.query(load_query(f"{base}/dataset_nodes.rq"))
        ],
        "dataset_properties": [
            [
                r["subject"].value,
                r["predicate"].value,
                r["isIRI"].value == "true",
                r["hasValue"].value == "true",
            ]
            for r in store.query(load_query(f"{base}/dataset_properties.rq"))
        ],
        "actual_stats": {
            "triples": int(stats_row["actualTriples"].value) if stats_row else 0,
            "entities": int(stats_row["actualEntities"].value) if stats_row else 0,
        },
    }


def is_parsable(path: Path):
    try:
        store.bulk_load(
            path=path,
            format=RdfFormat.N_TRIPLES,
            lenient=True
        )
        results = store.query("SELECT * WHERE { ?s ?p ?o } LIMIT 10")
        for row in results:
            print(row["s"], row["p"], row["o"])
        return True
    except ValueError:
        return False
