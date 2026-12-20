from datetime import date

import pytest
from pydantic import ValidationError

from macrotelos.data.catalogue import Catalogue


def test_uk_consumer_prices_change_definition_twice(catalogue: Catalogue) -> None:
    spec = catalogue.series_spec("oecd.stes_rev.GBR.M.CP")
    assert spec.span_on(date(2007, 2, 28)).definition == "GBR.RPI"
    assert spec.span_on(date(2007, 3, 31)).definition == "GBR.CPI"
    assert spec.span_on(date(2018, 5, 31)).definition == "GBR.CPI"
    assert spec.span_on(date(2018, 6, 30)).definition == "GBR.CPIH"


def test_every_target_has_one_definition_from_its_own_country(catalogue: Catalogue) -> None:
    assert len(catalogue.targets) == 6
    for target in catalogue.targets:
        assert target.definition.split(".")[0] == target.id.split(".")[0]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"issued_to": date(2018, 6, 30)}, "must only use GBR.CPI"),
        ({"issued_from": date(2007, 2, 1)}, "must only use GBR.CPI"),
        ({"series": "missing"}, "unknown series"),
        ({"series": "oecd.stes_rev.GBR.Q.B1GQ_Q"}, "must only use GBR.CPI"),
    ],
)
def test_a_target_cannot_mix_definitions(
    catalogue: Catalogue, change: dict[str, object], message: str
) -> None:
    raw = catalogue.model_dump()
    target = next(t for t in raw["targets"] if t["id"] == "GBR.cpi")
    target["segments"][0].update(change)
    with pytest.raises(ValidationError, match=message):
        Catalogue.model_validate(raw)


def test_repeated_and_unknown_names_are_refused(catalogue: Catalogue) -> None:
    raw = catalogue.model_dump()
    raw["series"][0]["spans"][0]["definition"] = "nonsense"
    with pytest.raises(ValidationError, match="unknown definition"):
        Catalogue.model_validate(raw)
    raw = catalogue.model_dump()
    raw["targets"] = [*raw["targets"], raw["targets"][0]]
    with pytest.raises(ValidationError, match="repeated target"):
        Catalogue.model_validate(raw)
