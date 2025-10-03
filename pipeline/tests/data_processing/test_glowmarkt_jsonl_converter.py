import json
import tempfile
from pathlib import Path
from datetime import datetime, timezone
import pytest

from pipeline.data_processing.glowmarkt_jsonl_converter import GlowmarktJSONLConverter


@pytest.fixture
def test_data_dir(tmp_path):
    data_dir = tmp_path / "glowmarkt_api_raw"
    data_dir.mkdir()
    return data_dir


@pytest.fixture
def converter():
    with tempfile.TemporaryDirectory() as temp_dir:
        yield GlowmarktJSONLConverter(output_dir=temp_dir)


def create_mock_data(resource_type, year, month, day, values, is_cost=False):
    data = {
        "resourceId": f"test-{resource_type}-{'cost' if is_cost else 'consumption'}-id",
        "name": f"{resource_type} {'cost' if is_cost else 'consumption'}",
        "units": "pence" if is_cost else "kWh",
        "classifier": f"{resource_type}.consumption{'.cost' if is_cost else ''}",
        "query": {
            "from": f"{year}-{month:02d}-01T00:00:00",
            "to": f"{year}-{month:02d}-28T00:00:00",
            "period": "PT30M"
        },
        "data": []
    }
    for i, value in enumerate(values):
        dt = datetime(year, month, day, i, 0, 0, tzinfo=timezone.utc)
        timestamp = int(dt.timestamp()) * 1000
        data["data"].append([timestamp, value])
    return data


def test_convert_glowmarkt_to_jsonl_by_year(converter, test_data_dir):
    # Create mock data for two years
    elec_consum_2024 = create_mock_data("electricity", 2024, 12, 31, [1.0, 2.0])
    elec_cost_2024 = create_mock_data("electricity", 2024, 12, 31, [0.1, 0.2], is_cost=True)
    gas_consum_2024 = create_mock_data("gas", 2024, 12, 31, [3.0, 4.0])
    gas_cost_2024 = create_mock_data("gas", 2024, 12, 31, [0.3, 0.4], is_cost=True)

    elec_consum_2025 = create_mock_data("electricity", 2025, 1, 1, [5.0])
    elec_cost_2025 = create_mock_data("electricity", 2025, 1, 1, [0.5], is_cost=True)
    gas_consum_2025 = create_mock_data("gas", 2025, 1, 1, [6.0])
    gas_cost_2025 = create_mock_data("gas", 2025, 1, 1, [0.6], is_cost=True)

    # Write mock data to files
    with open(test_data_dir / "electricity_consumption_20241201-20241231.json", "w") as f:
        json.dump(elec_consum_2024, f)
    with open(test_data_dir / "electricity_cost_20241201-20241231.json", "w") as f:
        json.dump(elec_cost_2024, f)
    with open(test_data_dir / "gas_consumption_20241201-20241231.json", "w") as f:
        json.dump(gas_consum_2024, f)
    with open(test_data_dir / "gas_cost_20241201-20241231.json", "w") as f:
        json.dump(gas_cost_2024, f)

    with open(test_data_dir / "electricity_consumption_20250101-20250131.json", "w") as f:
        json.dump(elec_consum_2025, f)
    with open(test_data_dir / "electricity_cost_20250101-20250131.json", "w") as f:
        json.dump(elec_cost_2025, f)
    with open(test_data_dir / "gas_consumption_20250101-20250131.json", "w") as f:
        json.dump(gas_consum_2025, f)
    with open(test_data_dir / "gas_cost_20250101-20250131.json", "w") as f:
        json.dump(gas_cost_2025, f)

    output_files = converter.convert_glowmarkt_to_jsonl_by_year(test_data_dir)

    assert len(output_files) == 2

    # Check 2024 summary
    summary_2024 = converter.output_dir / "2024_summary.jsonl"
    assert summary_2024.exists()
    with open(summary_2024, 'r') as f:
        lines = f.readlines()
        assert len(lines) == 1
        data = json.loads(lines[0])
        assert data["date"] == "2024-12-31"
        assert pytest.approx(data["electricity_consumption_sum"]) == 3.0
        assert pytest.approx(data["electricity_cost_sum"]) == 0.3
        assert pytest.approx(data["gas_consumption_sum"]) == 7.0
        assert pytest.approx(data["gas_cost_sum"]) == 0.7

    # Check 2025 summary
    summary_2025 = converter.output_dir / "2025_summary.jsonl"
    assert summary_2025.exists()
    with open(summary_2025, 'r') as f:
        lines = f.readlines()
        assert len(lines) == 1
        data = json.loads(lines[0])
        assert data["date"] == "2025-01-01"
        assert pytest.approx(data["electricity_consumption_sum"]) == 5.0
        assert pytest.approx(data["electricity_cost_sum"]) == 0.5
        assert pytest.approx(data["gas_consumption_sum"]) == 6.0
        assert pytest.approx(data["gas_cost_sum"]) == 0.6