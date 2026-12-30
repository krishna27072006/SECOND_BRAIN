from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.graph.extract import Extraction, definitions, passages, validate

TEXT = "Machine Learning (ML) uses labeled data."
DATA = {
    "entities": [{"name": "ML", "kind": "concept", "passage": 1}],
    "relationships": [
        {
            "source": {"name": "Machine Learning", "kind": "concept"},
            "target": {"name": "labeled data", "kind": "topic"},
            "kind": "USES",
            "predicate": "uses",
            "passage": 1,
        }
    ],
}


def test_strict_graph():
    spans = passages(
        [SimpleNamespace(id=1, content=TEXT, cue_times=[[0, 12.8, 3]], seconds=0)]
    )
    assert spans[1] == (1, TEXT, 12)
    assert definitions("Large Language Model (LLM)")["LLM"] == "Large Language Model"
    assert not definitions("Machine Learning (ML) Maximum Likelihood (ML)")
    result = Extraction.model_validate(DATA)
    nodes, links = validate(result, spans)
    assert not validate(
        Extraction.model_validate(
            {**DATA, "relationships": [{**DATA["relationships"][0], "kind": "CAUSES"}]}
        ),
        spans,
    )[1]
    assert len(nodes) == 2 and len(links) == 1
    for text in (
        "Machine Learning and labeled data.",
        "Machine Learning never uses labeled data.",
        "Something else uses labeled data.",
    ):
        assert not validate(result, {1: (1, text, None)})[1]
    assert not validate(result, {2: (1, TEXT, None)})[0]
    with pytest.raises(ValidationError):
        Extraction.model_validate({**DATA, "untrusted": 1})
    with pytest.raises(ValidationError):
        Extraction.model_validate(
            {
                "relationships": [{**DATA["relationships"][0], "kind": "MADE_UP"}],
                "entities": [],
            }
        )
