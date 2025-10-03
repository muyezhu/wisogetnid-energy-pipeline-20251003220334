import json
from pathlib import Path

import pytest

from pipeline.data_processing.glowmarkt_daily_converter import GlowmarktDailyJSONLConverter


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as handle:
        json.dump(data, handle)


def _consumption_payload(resource_id: str, name: str, readings: list) -> dict:
    return {
        "resourceId": resource_id,
        "name": name,
        "classifier": f"{name.split()[0]}.consumption",
        "units": "kWh",
        "query": {
            "from": "2024-01-01T00:00:00",
            "to": "2024-01-04T00:00:00",
            "period": "PT30M",
        },
        "data": readings,
    }


def _cost_payload(resource_id: str, name: str, readings: list) -> dict:
    return {
        "resourceId": resource_id,
        "name": name,
        "classifier": f"{name.split()[0]}.consumption.cost",
        "units": "pence",
        "query": {
            "from": "2024-01-01T00:00:00",
            "to": "2024-01-04T00:00:00",
            "period": "PT30M",
        },
        "data": readings,
    }


def _build_readings(values: dict) -> list:
    return [[timestamp, amount] for timestamp, amount in values.items()]


@pytest.fixture
def converter(tmp_path) -> GlowmarktDailyJSONLConverter:
    output_dir = tmp_path / "processed"
    output_dir.mkdir()
    return GlowmarktDailyJSONLConverter(output_dir=output_dir)


@pytest.fixture
def raw_directory(tmp_path) -> Path:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    return raw_dir


def _seed_initial_data(converter: GlowmarktDailyJSONLConverter, raw_directory: Path) -> Path:
    electricity_readings = _build_readings({
        1704067200: 1.0,
        1704070800: 2.0,
        1704153600: 3.0,
    })
    gas_readings = _build_readings({
        1704067200: 0.5,
        1704070800: 0.7,
        1704153600: 1.2,
    })

    electricity_costs = _build_readings({
        1704067200: 0.10,
        1704070800: 0.20,
        1704153600: 0.30,
    })
    gas_costs = _build_readings({
        1704067200: 0.05,
        1704070800: 0.06,
        1704153600: 0.07,
    })

    _write_json(
        raw_directory / "electricity_consumption_20240101_to_20240102.json",
        _consumption_payload("electricity-consumption", "electricity consumption", electricity_readings),
    )
    _write_json(
        raw_directory / "electricity_cost_20240101_to_20240102.json",
        _cost_payload("electricity-cost", "electricity cost", electricity_costs),
    )
    _write_json(
        raw_directory / "gas_consumption_20240101_to_20240102.json",
        _consumption_payload("gas-consumption", "gas consumption", gas_readings),
    )
    _write_json(
        raw_directory / "gas_cost_20240101_to_20240102.json",
        _cost_payload("gas-cost", "gas cost", gas_costs),
    )

    output_files = converter.convert_directory(raw_directory)

    assert len(output_files) == 1
    output_path = Path(output_files[0])
    assert output_path.exists()

    return output_path


def test_convert_directory_creates_year_file(converter, raw_directory):
    output_path = _seed_initial_data(converter, raw_directory)

    with open(output_path, "r") as handle:
        lines = [json.loads(line) for line in handle if line.strip()]

    assert len(lines) == 2

    first_day = lines[0]
    assert first_day["period"] == "P1D"
    assert first_day["timestamp_iso"] == "2024-01-01T00:00:00"
    assert pytest.approx(first_day["electricity_consumption"]) == 3.0
    assert pytest.approx(first_day["electricity_cost"]) == 0.30
    assert pytest.approx(first_day["gas_consumption"]) == 1.2
    assert pytest.approx(first_day["gas_cost"]) == 0.11

    second_day = lines[1]
    assert second_day["timestamp_iso"] == "2024-01-02T00:00:00"
    assert pytest.approx(second_day["electricity_consumption"]) == 3.0
    assert pytest.approx(second_day["gas_consumption"]) == 1.2

    assert "electricity_consumption_id" in first_day
    assert "gas_cost_unit" in first_day


def test_existing_year_data_is_preserved(converter, raw_directory, tmp_path):
    # Initial files with data for 1 and 2 January.
    _seed_initial_data(converter, raw_directory)

    # New directory only contains readings for 3 January.
    new_raw_dir = tmp_path / "raw_next"
    new_raw_dir.mkdir()

    electricity_readings = _build_readings({1704240000: 4.0})
    electricity_costs = _build_readings({1704240000: 0.40})

    _write_json(
        new_raw_dir / "electricity_consumption_20240103_to_20240104.json",
        _consumption_payload("electricity-consumption", "electricity consumption", electricity_readings),
    )
    _write_json(
        new_raw_dir / "electricity_cost_20240103_to_20240104.json",
        _cost_payload("electricity-cost", "electricity cost", electricity_costs),
    )

    converter.convert_directory(new_raw_dir)

    output_path = converter.output_dir / "all_resources_daily_2024.jsonl"
    with open(output_path, "r") as handle:
        lines = [json.loads(line) for line in handle if line.strip()]

    assert len(lines) == 3
    third_day = next(entry for entry in lines if entry["timestamp_iso"] == "2024-01-03T00:00:00")
    assert pytest.approx(third_day["electricity_consumption"]) == 4.0
    assert pytest.approx(third_day["electricity_cost"]) == 0.40

    first_day = next(entry for entry in lines if entry["timestamp_iso"] == "2024-01-01T00:00:00")
    assert pytest.approx(first_day["electricity_consumption"]) == 3.0
    assert pytest.approx(first_day["gas_consumption"]) == 1.2
