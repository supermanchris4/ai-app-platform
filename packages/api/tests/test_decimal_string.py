"""Unit tests for DecimalString: decimal values travel as strings and never lose a digit."""

from decimal import Decimal
from typing import Annotated, Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, TypeAdapter, ValidationError

from ai_app_platform.errors import install_error_handlers
from ai_app_platform.schemas import DecimalString

# An example's bounds: an absolute value below 10^12, with at most 10 decimal places.
READING = DecimalString(max_digits=22, decimal_places=10, gt=Decimal(-(10**12)), lt=Decimal(10**12))
Reading = Annotated[Decimal, READING]


class ReadingIn(BaseModel):
    value: Reading


class ReadingOut(BaseModel):
    value: Reading


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    install_error_handlers(app)

    @app.post("/readings")
    def record(body: ReadingIn) -> dict[str, str]:
        return {"received": repr(body.value)}

    @app.get("/readings/{text}")
    def show(text: str) -> ReadingOut:
        return ReadingOut(value=Decimal(text))

    return TestClient(app)


def post_raw(client: TestClient, body: str) -> Any:
    return client.post("/readings", content=body, headers={"content-type": "application/json"})


def issue(response: Any) -> str:
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "value"
    return error["details"][0]["issue"]


def test_a_string_arrives_with_every_digit(client: TestClient) -> None:
    response = client.post("/readings", json={"value": "123456789012.1234567891"})

    assert response.status_code == 200
    assert response.json()["received"] == "Decimal('123456789012.1234567891')"


def test_a_value_at_the_full_22_digits_is_kept_exactly(client: TestClient) -> None:
    response = client.post("/readings", json={"value": "-999999999999.9999999999"})

    assert response.status_code == 200
    assert response.json()["received"] == "Decimal('-999999999999.9999999999')"


def test_trailing_zeros_are_kept_as_sent(client: TestClient) -> None:
    response = client.post("/readings", json={"value": "7.20"})

    assert response.json()["received"] == "Decimal('7.20')"


@pytest.mark.parametrize("body", ['{"value": 123456789012.1234567891}', '{"value": 0.1}', '{"value": 7}'])
def test_a_json_number_is_refused_rather_than_cut_to_a_float(client: TestClient, body: str) -> None:
    assert issue(post_raw(client, body)) == 'Must be a decimal number written as a string, such as "7.25"'


@pytest.mark.parametrize("body", ['{"value": true}', '{"value": null}', '{"value": ["1"]}'])
def test_other_json_types_are_refused(client: TestClient, body: str) -> None:
    assert issue(post_raw(client, body)) == 'Must be a decimal number written as a string, such as "7.25"'


def test_a_missing_value_is_refused(client: TestClient) -> None:
    response = client.post("/readings", json={})

    assert response.status_code == 400


@pytest.mark.parametrize(
    "text",
    ["1e2", "+1", "01.5", ".5", "1.", " 1", "1 ", "1,000", "NaN", "Infinity", "", "-", "0x10", "1.2.3"],
)
def test_text_that_is_not_a_plain_decimal_is_refused(client: TestClient, text: str) -> None:
    assert issue(client.post("/readings", json={"value": text})).startswith("Must be a decimal number with at most")


def test_one_more_decimal_place_than_allowed_is_refused(client: TestClient) -> None:
    assert client.post("/readings", json={"value": "1.1234567891"}).status_code == 200
    assert issue(client.post("/readings", json={"value": "1.12345678912"})) == (
        "Must be a decimal number with at most 12 digits before the point and 10 after it"
    )


def test_one_more_whole_digit_than_allowed_is_refused(client: TestClient) -> None:
    assert issue(client.post("/readings", json={"value": "1000000000000"})).startswith("Must be a decimal number")


@pytest.mark.parametrize("text", ["1000000000000", "-1000000000000"])
def test_the_exclusive_bounds_themselves_are_refused(text: str) -> None:
    # Twelve whole digits fit the bounds' own size, so the bound is what refuses them, not the pattern.
    wide = TypeAdapter(
        Annotated[Decimal, DecimalString(max_digits=23, decimal_places=10, gt=Decimal(-(10**12)), lt=Decimal(10**12))]
    )
    with pytest.raises(ValidationError, match="greater than|less than"):
        wide.validate_python(text)


def test_values_just_inside_the_bounds_are_accepted(client: TestClient) -> None:
    assert client.post("/readings", json={"value": "999999999999.9999999999"}).status_code == 200
    assert client.post("/readings", json={"value": "-999999999999.9999999999"}).status_code == 200


def test_inclusive_bounds_accept_the_bound_and_refuse_beyond_it() -> None:
    percent = TypeAdapter(
        Annotated[Decimal, DecimalString(max_digits=5, decimal_places=2, ge=Decimal(0), le=Decimal(100))]
    )

    assert percent.validate_python("0") == Decimal(0)
    assert percent.validate_python("100.00") == Decimal(100)
    with pytest.raises(ValidationError):
        percent.validate_python("100.01")
    with pytest.raises(ValidationError):
        percent.validate_python("-0.01")


def test_a_decimal_made_in_code_is_accepted() -> None:
    assert ReadingOut(value=Decimal("7.25")).value == Decimal("7.25")


def test_a_float_made_in_code_is_refused() -> None:
    with pytest.raises(ValidationError):
        ReadingOut(value=0.1)  # type: ignore[arg-type]


@pytest.mark.parametrize(("stored", "written"), [("1E+2", "100"), ("7.20", "7.20"), ("-0.0000000001", "-0.0000000001")])
def test_a_response_writes_plain_decimal_text(client: TestClient, stored: str, written: str) -> None:
    response = client.get(f"/readings/{stored}")

    assert response.json() == {"value": written}


def test_the_openapi_document_describes_a_string_with_a_pattern(client: TestClient) -> None:
    schemas = client.get("/openapi.json").json()["components"]["schemas"]

    expected = {"type": "string", "format": "decimal", "pattern": r"^-?(0|[1-9]\d{0,11})(\.\d{1,10})?$"}
    for model in ("ReadingIn", "ReadingOut"):
        described = schemas[model]["properties"]["value"]
        assert {key: described[key] for key in expected} == expected
        assert "anyOf" not in described and "number" not in str(described)


@pytest.mark.parametrize(
    ("definition", "accepted", "refused"),
    [
        ({"max_digits": 4, "decimal_places": 0}, "9999", "1.5"),
        ({"max_digits": 3, "decimal_places": 3}, "0.125", "1.125"),
    ],
)
def test_whole_numbers_and_fractions_only_have_their_own_patterns(
    definition: dict[str, int], accepted: str, refused: str
) -> None:
    adapter = TypeAdapter(Annotated[Decimal, DecimalString(**definition, ge=Decimal(-10000), le=Decimal(10000))])

    assert adapter.validate_python(accepted) == Decimal(accepted)
    with pytest.raises(ValidationError):
        adapter.validate_python(refused)


@pytest.mark.parametrize(
    "definition",
    [
        {"max_digits": 5, "decimal_places": 2, "le": Decimal(1)},
        {"max_digits": 5, "decimal_places": 2, "ge": Decimal(0)},
        {"max_digits": 5, "decimal_places": 2, "ge": Decimal(0), "gt": Decimal(0), "le": Decimal(1)},
        {"max_digits": 5, "decimal_places": 2, "ge": Decimal(0), "le": Decimal(1), "lt": Decimal(1)},
        {"max_digits": 2, "decimal_places": 3, "ge": Decimal(0), "le": Decimal(1)},
        {"max_digits": 0, "decimal_places": 0, "ge": Decimal(0), "le": Decimal(1)},
        {"max_digits": 5, "decimal_places": -1, "ge": Decimal(0), "le": Decimal(1)},
    ],
)
def test_a_definition_without_its_digits_places_or_both_bounds_is_refused(definition: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        DecimalString(**definition)
