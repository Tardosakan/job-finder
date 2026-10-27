import pydantic
import pytest
from factories import sample_contact, sample_cv

from job_finder.cv.model import IMPORT_SCHEMA, ImportAnswer, Job, MasterCV


def _objects(schema: dict) -> list[dict]:
    found = []
    if schema.get("type") == "object":
        found.append(schema)
    for value in schema.values():
        if isinstance(value, dict):
            found += _objects(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    found += _objects(item)
    return found


def test_import_schema_is_strict():
    objects = _objects(IMPORT_SCHEMA)
    assert len(objects) >= 9  # answer, contact, cv and its six item kinds
    for obj in objects:
        assert obj["additionalProperties"] is False
        assert sorted(obj["required"]) == sorted(obj["properties"])


def test_bad_date_rejected():
    job = sample_cv().experience[0].model_dump()
    with pytest.raises(pydantic.ValidationError):
        Job.model_validate({**job, "start": "05/2021"})


def test_sample_cv_round_trips():
    answer = ImportAnswer(
        language="hu", contact=sample_contact(), cv=sample_cv(), unsure=[]
    )
    again = ImportAnswer.model_validate_json(answer.model_dump_json())
    assert again == answer
    assert MasterCV.model_validate_json(sample_cv().model_dump_json()) == sample_cv()
