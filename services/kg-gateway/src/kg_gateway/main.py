from fastapi import FastAPI
from pyoxigraph import RdfFormat, Store

from kg_gateway.sparql_query import extract_iri_uniqueness_inputs

app = FastAPI()
store = Store()


@app.get("/extract/compliance/iri-uniqueness")
def get_iri_uniqueness_inputs() -> dict[str, list[list[str]]]:
    return extract_iri_uniqueness_inputs(store)
