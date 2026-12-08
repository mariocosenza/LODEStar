from pyoxigraph import parse, RdfFormat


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

