import json
import os
import pytest
import tempfile
from pathlib import Path
from datetime import datetime, date

from pipeline.data_processing.daily_aggregator import DailyAggregator


class TestDailyAggregator:
    
    @pytest.fixture
    def aggregator(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            yield DailyAggregator(output_dir=temp_dir)
    
    @pytest.fixture
    def electricity_consumption_data(self):
        """Sample electricity consumption data with multiple readings per day."""
        return {
            "resourceId": "04678775-6c72-43c9-8378-c9914756384a",
            "name": "electricity consumption",
            "units": "kWh",
            "classifier": "electricity.consumption",
            "query": {
                "from": "2025-02-01T00:00:00",
                "to": "2025-02-03T00:00:00",
                "period": "PT30M"
            },
            "data": [
                # Feb 1, 2025 - multiple readings
                [1738368000000, 0.047],  # 00:00
                [1738369800000, 0.059],  # 00:30
                [1738371600000, 0.039],  # 01:00
                [1738373400000, 0.042],  # 01:30
                # Feb 2, 2025 - multiple readings  
                [1738454400000, 0.055],  # 00:00
                [1738456200000, 0.061],  # 00:30
                [1738458000000, 0.048],  # 01:00
            ]
        }
    
    @pytest.fixture
    def electricity_cost_data(self):
        """Sample electricity cost data matching consumption timestamps."""
        return {
            "resourceId": "936f529b-1b68-4110-9fd9-b227eced10ae",
            "name": "electricity cost",
            "units": "pence",
            "classifier": "electricity.consumption.cost",
            "query": {
                "from": "2025-02-01T00:00:00",
                "to": "2025-02-03T00:00:00",
                "period": "PT30M"
            },
            "data": [
                # Feb 1, 2025 - costs
                [1738368000000, 0.78773],
                [1738369800000, 0.44709],
                [1738371600000, 0.5123],
                [1738373400000, 0.6234],
                # Feb 2, 2025 - costs
                [1738454400000, 0.8123],
                [1738456200000, 0.9234],
                [1738458000000, 0.7456],
            ]
        }
    
    @pytest.fixture
    def gas_consumption_data(self):
        """Sample gas consumption data."""
        return {
            "resourceId": "e7d48c5a-b142-49f2-8a65-c79d3fb5c7e4",
            "name": "gas consumption",
            "classifier": "gas.consumption",
            "units": "kWh",
            "query": {
                "from": "2025-02-01T00:00:00",
                "to": "2025-02-03T00:00:00",
                "period": "PT30M"
            },
            "data": [
                # Feb 1, 2025
                [1738368000000, 4.08431],
                [1738369800000, 2.05337],
                # Feb 2, 2025
                [1738454400000, 3.1234],
                [1738456200000, 1.5678],
            ]
        }
    
    @pytest.fixture
    def gas_cost_data(self):
        """Sample gas cost data."""
        return {
            "resourceId": "20cb0793-1adb-4d7f-92f4-fa30ddbf1f35",
            "name": "gas cost",
            "classifier": "gas.consumption.cost",
            "units": "pence",
            "query": {
                "from": "2025-02-01T00:00:00",
                "to": "2025-02-03T00:00:00",
                "period": "PT30M"
            },
            "data": [
                # Feb 1, 2025
                [1738368000000, 12.345],
                [1738369800000, 6.789],
                # Feb 2, 2025
                [1738454400000, 9.876],
                [1738456200000, 4.321],
            ]
        }
    
    @pytest.fixture
    def mixed_year_data(self):
        """Data spanning multiple years for yearly file testing."""
        return {
            "resourceId": "test-multi-year",
            "name": "electricity consumption",
            "units": "kWh",
            "classifier": "electricity.consumption",
            "query": {
                "from": "2024-12-30T00:00:00",
                "to": "2025-01-02T00:00:00",
                "period": "P1D"
            },
            "data": [
                # Dec 30, 2024
                [1735516800000, 10.5],
                # Dec 31, 2024
                [1735603200000, 12.3],
                # Jan 1, 2025
                [1735689600000, 15.7],
                # Jan 2, 2025
                [1735776000000, 14.2],
            ]
        }
    
    def test_constructor_creates_output_directory(self):
        """Test that the constructor creates the output directory."""
        nonexistent_dir_path = Path(tempfile.mkdtemp()) / "test_daily_output"
        assert not nonexistent_dir_path.exists()
        
        aggregator = DailyAggregator(output_dir=str(nonexistent_dir_path))
        assert nonexistent_dir_path.exists()
    
    def test_extract_resource_type(self, aggregator):
        """Test resource type extraction from names."""
        assert aggregator.extract_resource_type("electricity consumption") == "electricity"
        assert aggregator.extract_resource_type("gas cost") == "gas"
        assert aggregator.extract_resource_type("water usage") == "water"
        assert aggregator.extract_resource_type("unknown resource") == "energy"
        assert aggregator.extract_resource_type("") == "energy"
    
    def test_is_consumption_file(self, aggregator, electricity_consumption_data, electricity_cost_data):
        """Test identification of consumption vs cost files."""
        assert aggregator.is_consumption_file(electricity_consumption_data) == True
        assert aggregator.is_consumption_file(electricity_cost_data) == False
        
        # Test with different indicators
        assert aggregator.is_consumption_file({"name": "energy usage", "units": "kWh"}) == True
        assert aggregator.is_consumption_file({"name": "energy price", "units": "pence"}) == False
        assert aggregator.is_consumption_file({"classifier": "gas.consumption"}) == True
        assert aggregator.is_consumption_file({"classifier": "gas.consumption.cost"}) == False
    
    def test_aggregate_daily_data(self, aggregator, electricity_consumption_data):
        """Test daily aggregation of readings."""
        daily_data = aggregator.aggregate_daily_data(electricity_consumption_data)
        
        # Should have 2 days of data
        assert len(daily_data) == 2
        assert "2025-02-01" in daily_data
        assert "2025-02-02" in daily_data
        
        # Check Feb 1 aggregation (4 readings: 0.047 + 0.059 + 0.039 + 0.042 = 0.187)
        feb1 = daily_data["2025-02-01"]
        assert feb1["count"] == 4
        assert abs(feb1["value"] - 0.187) < 0.001
        
        # Check Feb 2 aggregation (3 readings: 0.055 + 0.061 + 0.048 = 0.164)
        feb2 = daily_data["2025-02-02"]
        assert feb2["count"] == 3
        assert abs(feb2["value"] - 0.164) < 0.001
    
    def test_merge_consumption_and_cost_daily(self, aggregator, electricity_consumption_data, electricity_cost_data):
        """Test merging of consumption and cost data at daily level."""
        merged_daily, metadata = aggregator.merge_consumption_and_cost_daily(
            electricity_consumption_data,
            electricity_cost_data
        )
        
        # Check metadata
        assert metadata["resource_type"] == "electricity"
        assert metadata["consumption_id"] == "04678775-6c72-43c9-8378-c9914756384a"
        assert metadata["cost_id"] == "936f529b-1b68-4110-9fd9-b227eced10ae"
        assert metadata["consumption_unit"] == "kWh"
        assert metadata["cost_unit"] == "pence"
        
        # Check daily data
        assert len(merged_daily) == 2
        
        # Check Feb 1 data
        feb1 = merged_daily["2025-02-01"]
        assert abs(feb1["consumption_value"] - 0.187) < 0.001
        assert abs(feb1["cost_value"] - 2.37052) < 0.001  # 0.78773 + 0.44709 + 0.5123 + 0.6234
        assert feb1["consumption_count"] == 4
        assert feb1["cost_count"] == 4
        
        # Check Feb 2 data
        feb2 = merged_daily["2025-02-02"]
        assert abs(feb2["consumption_value"] - 0.164) < 0.001
        assert abs(feb2["cost_value"] - 2.4813) < 0.001  # 0.8123 + 0.9234 + 0.7456
        assert feb2["consumption_count"] == 3
        assert feb2["cost_count"] == 3
    
    def test_merge_consumption_only(self, aggregator, electricity_consumption_data):
        """Test merging with only consumption data (no cost)."""
        merged_daily, metadata = aggregator.merge_consumption_and_cost_daily(
            electricity_consumption_data,
            None
        )
        
        # Check metadata - should not have cost fields
        assert metadata["resource_type"] == "electricity"
        assert metadata["consumption_id"] == "04678775-6c72-43c9-8378-c9914756384a"
        assert "cost_id" not in metadata
        
        # Check daily data
        feb1 = merged_daily["2025-02-01"]
        assert abs(feb1["consumption_value"] - 0.187) < 0.001
        assert feb1["cost_value"] is None
        assert feb1["cost_count"] is None
    
    def test_convert_single_file_to_daily(self, aggregator, electricity_consumption_data, tmp_path):
        """Test conversion of a single file to daily JSONL."""
        # Save test data to file
        input_file = tmp_path / "test_consumption.json"
        with open(input_file, 'w') as f:
            json.dump(electricity_consumption_data, f)
        
        # Convert to daily
        output_file = aggregator.convert_single_file_to_daily(input_file)
        
        assert Path(output_file).exists()
        
        # Read and verify output
        with open(output_file, 'r') as f:
            lines = f.readlines()
        
        assert len(lines) == 2  # 2 days of data
        
        # Check first day
        day1 = json.loads(lines[0])
        assert day1["date"] == "2025-02-01"
        assert abs(day1["value"] - 0.187) < 0.001
        assert day1["reading_count"] == 4
        assert day1["resource_type"] == "electricity"
        assert day1["resource_name"] == "electricity consumption"
        
        # Check second day
        day2 = json.loads(lines[1])
        assert day2["date"] == "2025-02-02"
        assert abs(day2["value"] - 0.164) < 0.001
        assert day2["reading_count"] == 3
    
    def test_find_matching_files(self, aggregator, tmp_path, 
                                 electricity_consumption_data, electricity_cost_data,
                                 gas_consumption_data, gas_cost_data):
        """Test finding and grouping files by resource type and consumption/cost."""
        # Create test files
        files = [
            ("elec_consumption.json", electricity_consumption_data),
            ("elec_cost.json", electricity_cost_data),
            ("gas_consumption.json", gas_consumption_data),
            ("gas_cost.json", gas_cost_data),
        ]
        
        for filename, data in files:
            with open(tmp_path / filename, 'w') as f:
                json.dump(data, f)
        
        # Find and group files
        grouped = aggregator.find_matching_files(tmp_path)
        
        # Check structure
        assert "electricity" in grouped
        assert "gas" in grouped
        
        # Check electricity files
        assert len(grouped["electricity"]["consumption"]) == 1
        assert len(grouped["electricity"]["cost"]) == 1
        assert "elec_consumption.json" in str(grouped["electricity"]["consumption"][0])
        assert "elec_cost.json" in str(grouped["electricity"]["cost"][0])
        
        # Check gas files
        assert len(grouped["gas"]["consumption"]) == 1
        assert len(grouped["gas"]["cost"]) == 1
        assert "gas_consumption.json" in str(grouped["gas"]["consumption"][0])
        assert "gas_cost.json" in str(grouped["gas"]["cost"][0])
    
    def test_process_directory_to_yearly_files(self, aggregator, tmp_path,
                                              electricity_consumption_data, electricity_cost_data,
                                              gas_consumption_data, gas_cost_data):
        """Test processing a directory to create yearly JSONL files."""
        # Create test files
        files = [
            ("elec_consumption.json", electricity_consumption_data),
            ("elec_cost.json", electricity_cost_data),
            ("gas_consumption.json", gas_consumption_data),
            ("gas_cost.json", gas_cost_data),
        ]
        
        for filename, data in files:
            with open(tmp_path / filename, 'w') as f:
                json.dump(data, f)
        
        # Process directory
        output_files = aggregator.process_directory_to_yearly_files(tmp_path, include_existing_jsonl=False)
        
        # Should create one file for 2025
        assert len(output_files) == 1
        assert "2025" in output_files[0]
        assert "daily" in output_files[0]
        
        # Read and verify the output
        with open(output_files[0], 'r') as f:
            lines = f.readlines()
        
        # Should have 2 days of data
        assert len(lines) == 2
        
        # Check Feb 1 entry - should have both electricity and gas
        feb1 = json.loads(lines[0])
        assert feb1["date"] == "2025-02-01"
        
        # Electricity data
        assert "electricity_consumption" in feb1
        assert abs(feb1["electricity_consumption"] - 0.187) < 0.001
        assert abs(feb1["electricity_cost"] - 2.37052) < 0.001
        assert feb1["electricity_consumption_unit"] == "kWh"
        assert feb1["electricity_cost_unit"] == "pence"
        
        # Gas data
        assert "gas_consumption" in feb1
        assert abs(feb1["gas_consumption"] - 6.13768) < 0.001  # 4.08431 + 2.05337
        assert abs(feb1["gas_cost"] - 19.134) < 0.001  # 12.345 + 6.789
        assert feb1["gas_consumption_unit"] == "kWh"
        assert feb1["gas_cost_unit"] == "pence"
        
        # Check Feb 2 entry
        feb2 = json.loads(lines[1])
        assert feb2["date"] == "2025-02-02"
        assert abs(feb2["electricity_consumption"] - 0.164) < 0.001
        assert abs(feb2["gas_consumption"] - 4.6912) < 0.001  # 3.1234 + 1.5678
    
    def test_multi_year_data_separation(self, aggregator, tmp_path, mixed_year_data):
        """Test that data from different years goes into separate files."""
        # Create test file
        with open(tmp_path / "multi_year.json", 'w') as f:
            json.dump(mixed_year_data, f)
        
        # Process directory
        output_files = aggregator.process_directory_to_yearly_files(tmp_path, include_existing_jsonl=False)
        
        # Should create two files (2024 and 2025)
        assert len(output_files) == 2
        
        # Find the files
        file_2024 = [f for f in output_files if "2024" in f][0]
        file_2025 = [f for f in output_files if "2025" in f][0]
        
        # Check 2024 file
        with open(file_2024, 'r') as f:
            lines_2024 = f.readlines()
        
        assert len(lines_2024) == 2  # Dec 30 and 31
        dec30 = json.loads(lines_2024[0])
        assert dec30["date"] == "2024-12-30"
        assert dec30["electricity_consumption"] == 10.5
        
        dec31 = json.loads(lines_2024[1])
        assert dec31["date"] == "2024-12-31"
        assert dec31["electricity_consumption"] == 12.3
        
        # Check 2025 file
        with open(file_2025, 'r') as f:
            lines_2025 = f.readlines()
        
        assert len(lines_2025) == 2  # Jan 1 and 2
        jan1 = json.loads(lines_2025[0])
        assert jan1["date"] == "2025-01-01"
        assert jan1["electricity_consumption"] == 15.7
        
        jan2 = json.loads(lines_2025[1])
        assert jan2["date"] == "2025-01-02"
        assert jan2["electricity_consumption"] == 14.2
    
    def test_include_existing_jsonl_data(self, aggregator, tmp_path):
        """Test inclusion of existing JSONL data in yearly aggregates."""
        # Create a mock processed directory with existing JSONL
        processed_dir = tmp_path / "processed"
        processed_dir.mkdir()
        
        # Create an existing all_resources JSONL file
        existing_jsonl = processed_dir / "all_resources_202501.jsonl"
        existing_data = [
            {
                "timestamp": 1735689600000,  # Jan 1, 2025
                "electricity_consumption": 5.0,
                "electricity_cost": 50.0,
                "electricity_consumption_id": "existing-id",
                "electricity_consumption_unit": "kWh",
            },
            {
                "timestamp": 1735693200000,  # Jan 1, 2025 (later in day)
                "electricity_consumption": 3.0,
                "electricity_cost": 30.0,
            },
            {
                "timestamp": 1735776000000,  # Jan 2, 2025
                "electricity_consumption": 7.0,
                "electricity_cost": 70.0,
            }
        ]
        
        with open(existing_jsonl, 'w') as f:
            for entry in existing_data:
                f.write(json.dumps(entry) + '\n')
        
        # Create new raw data for Jan 1 (should be combined with existing)
        new_data = {
            "resourceId": "new-id",
            "name": "gas consumption",
            "units": "kWh",
            "classifier": "gas.consumption",
            "query": {
                "from": "2025-01-01T00:00:00",
                "to": "2025-01-02T00:00:00",
                "period": "P1D"
            },
            "data": [
                [1735689600000, 10.0],  # Jan 1, 2025
            ]
        }
        
        raw_dir = tmp_path / "raw"
        raw_dir.mkdir()
        with open(raw_dir / "gas.json", 'w') as f:
            json.dump(new_data, f)
        
        # Process with existing JSONL inclusion
        yearly_data = {}
        aggregator._include_existing_jsonl_data(processed_dir, yearly_data)
        
        # Check that existing data was included
        assert "2025" in yearly_data
        assert "2025-01-01" in yearly_data["2025"]
        assert "2025-01-02" in yearly_data["2025"]
        
        # Jan 1 should have summed values (5.0 + 3.0 = 8.0)
        jan1 = yearly_data["2025"]["2025-01-01"]
        assert jan1["electricity_consumption"] == 8.0
        assert jan1["electricity_cost"] == 80.0
        assert jan1["electricity_consumption_id"] == "existing-id"
        
        # Jan 2 should have single value
        jan2 = yearly_data["2025"]["2025-01-02"]
        assert jan2["electricity_consumption"] == 7.0
        assert jan2["electricity_cost"] == 70.0
    
    def test_empty_directory(self, aggregator, tmp_path):
        """Test processing an empty directory."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        
        output_files = aggregator.process_directory_to_yearly_files(empty_dir, include_existing_jsonl=False)
        
        assert len(output_files) == 0
    
    def test_malformed_json_handling(self, aggregator, tmp_path):
        """Test handling of malformed JSON files."""
        # Create a malformed JSON file
        bad_file = tmp_path / "bad.json"
        with open(bad_file, 'w') as f:
            f.write("{ this is not valid json")
        
        # Should handle gracefully
        grouped = aggregator.find_matching_files(tmp_path)
        assert len(grouped) == 0  # Should skip the bad file
    
    def test_missing_timestamps(self, aggregator):
        """Test handling of data with missing or invalid timestamps."""
        data_with_bad_timestamps = {
            "name": "electricity consumption",
            "units": "kWh",
            "data": [
                [1735689600000, 5.0],  # Valid
                ["not-a-timestamp", 3.0],  # Invalid
                [None, 2.0],  # None
                [],  # Empty
                [1735776000000],  # Missing value
            ]
        }
        
        daily_data = aggregator.aggregate_daily_data(data_with_bad_timestamps)
        
        # Should only process valid entries
        assert len(daily_data) == 1  # Only the valid timestamp
        assert "2025-01-01" in daily_data
        assert daily_data["2025-01-01"]["value"] == 5.0
        assert daily_data["2025-01-01"]["count"] == 1