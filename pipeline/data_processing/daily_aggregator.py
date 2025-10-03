#!/usr/bin/env python
import json
import logging
import os
from collections import defaultdict
from datetime import datetime, date
from pathlib import Path
from typing import Dict, List, Optional, Union, Any, Tuple

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class DailyAggregator:
    """
    Converts raw Glowmarkt API JSON files into yearly JSONL files with daily summaries.
    Each line in the output represents one day with summed consumption and cost.
    """
    
    def __init__(self, output_dir: Optional[str] = None):
        self.output_dir = Path(output_dir) if output_dir else Path("data/processed/daily")
        os.makedirs(self.output_dir, exist_ok=True)
    
    def load_json_from_file(self, file_path: Union[str, Path]) -> Dict[str, Any]:
        """Load JSON data from a file."""
        path = Path(file_path)
        logger.info(f"Loading data from {path}")
        with open(path, 'r') as file_handle:
            return json.load(file_handle)
    
    def extract_resource_type(self, resource_name: str) -> str:
        """Extract resource type from resource name."""
        if not resource_name:
            return "energy"
        
        words = resource_name.lower().split()
        if words and words[0] in ["electricity", "gas", "water"]:
            return words[0]
        return "energy"
    
    def is_consumption_file(self, data: Dict[str, Any]) -> bool:
        """Determine if the data represents consumption (not cost)."""
        name = data.get("name", data.get("resource_name", "")).lower()
        classifier = data.get("classifier", data.get("resource_classifier", "")).lower()
        units = data.get("units", data.get("resource_unit", "")).lower()
        
        # Check if it's a cost file
        if "cost" in name or "cost" in classifier or units in ["pence", "pounds", "£", "p"]:
            return False
        
        # Check if it's a consumption file
        if "consumption" in name or "consumption" in classifier or units in ["kwh", "m3", "m³"]:
            return True
        
        # Default to consumption if unclear
        return True
    
    def aggregate_daily_data(self, data: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        """
        Aggregate readings by day, summing values for each day.
        Returns a dictionary keyed by date string (YYYY-MM-DD).
        """
        daily_aggregates = defaultdict(lambda: {"value": 0, "count": 0})
        
        readings = data.get("data", data.get("readings", []))
        
        for reading in readings:
            if isinstance(reading, list) and len(reading) >= 2:
                timestamp, value = reading[0], reading[1]
                
                # Convert timestamp to date
                try:
                    if isinstance(timestamp, (int, float)):
                        time_seconds = timestamp / 1000 if timestamp > 9999999999 else timestamp
                        reading_date = datetime.fromtimestamp(time_seconds).date()
                        date_str = reading_date.isoformat()
                        
                        # Sum the values for each day
                        daily_aggregates[date_str]["value"] += value
                        daily_aggregates[date_str]["count"] += 1
                        daily_aggregates[date_str]["date"] = reading_date
                except (ValueError, TypeError, OverflowError) as e:
                    logger.warning(f"Failed to process timestamp {timestamp}: {e}")
        
        return dict(daily_aggregates)
    
    def merge_consumption_and_cost_daily(
        self, 
        consumption_data: Dict[str, Any], 
        cost_data: Optional[Dict[str, Any]] = None
    ) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Any]]:
        """
        Merge consumption and cost data at daily level.
        Returns daily aggregates and metadata.
        """
        resource_name = consumption_data.get("name", consumption_data.get("resource_name", "energy"))
        resource_type = self.extract_resource_type(resource_name)
        
        # Aggregate consumption data by day
        consumption_daily = self.aggregate_daily_data(consumption_data)
        
        # Aggregate cost data by day if provided
        cost_daily = self.aggregate_daily_data(cost_data) if cost_data else {}
        
        # Merge consumption and cost data
        merged_daily = {}
        all_dates = set(consumption_daily.keys()) | set(cost_daily.keys())
        
        for date_str in all_dates:
            merged_daily[date_str] = {
                "date": date_str,
                "consumption_value": consumption_daily.get(date_str, {}).get("value", 0),
                "consumption_count": consumption_daily.get(date_str, {}).get("count", 0),
                "cost_value": cost_daily.get(date_str, {}).get("value", 0) if cost_daily else None,
                "cost_count": cost_daily.get(date_str, {}).get("count", 0) if cost_daily else None
            }
        
        # Build metadata
        metadata = {
            "resource_type": resource_type,
            "consumption_id": consumption_data.get("resourceId", consumption_data.get("resource_id", "unknown")),
            "consumption_name": consumption_data.get("name", consumption_data.get("resource_name", "energy consumption")),
            "consumption_unit": consumption_data.get("units", consumption_data.get("resource_unit", "kWh")),
            "consumption_classifier": consumption_data.get("classifier", consumption_data.get("resource_classifier", "unknown")),
        }
        
        if cost_data:
            metadata.update({
                "cost_id": cost_data.get("resourceId", cost_data.get("resource_id", "unknown")),
                "cost_name": cost_data.get("name", cost_data.get("resource_name", "energy cost")),
                "cost_unit": cost_data.get("units", cost_data.get("resource_unit", "pence")),
                "cost_classifier": cost_data.get("classifier", cost_data.get("resource_classifier", "unknown")),
            })
        
        return merged_daily, metadata
    
    def find_matching_files(self, directory: Union[str, Path]) -> Dict[str, List[Path]]:
        """
        Find all JSON files in directory and group them by resource type and consumption/cost.
        Returns a nested dictionary: {resource_type: {"consumption": [files], "cost": [files]}}
        """
        directory = Path(directory)
        all_files = list(directory.glob("*.json"))
        
        grouped_files = defaultdict(lambda: {"consumption": [], "cost": []})
        
        for file_path in all_files:
            try:
                data = self.load_json_from_file(file_path)
                resource_name = data.get("name", data.get("resource_name", ""))
                resource_type = self.extract_resource_type(resource_name)
                
                if self.is_consumption_file(data):
                    grouped_files[resource_type]["consumption"].append(file_path)
                else:
                    grouped_files[resource_type]["cost"].append(file_path)
            except Exception as e:
                logger.warning(f"Failed to process file {file_path}: {e}")
        
        return dict(grouped_files)
    
    def process_directory_to_yearly_files(
        self, 
        directory: Union[str, Path],
        include_existing_jsonl: bool = True
    ) -> List[str]:
        """
        Process all JSON files in a directory and create yearly JSONL files with daily summaries.
        
        Args:
            directory: Directory containing raw JSON files
            include_existing_jsonl: If True, also include data from existing processed JSONL files
        
        Returns:
            List of created output files
        """
        directory = Path(directory)
        grouped_files = self.find_matching_files(directory)
        
        # Store all daily data grouped by year and resource type
        yearly_data = defaultdict(lambda: defaultdict(dict))
        
        # Process raw JSON files
        for resource_type, file_groups in grouped_files.items():
            consumption_files = file_groups["consumption"]
            cost_files = file_groups["cost"]
            
            logger.info(f"Processing {resource_type}: {len(consumption_files)} consumption files, {len(cost_files)} cost files")
            
            # Process each consumption file
            for consumption_file in consumption_files:
                try:
                    consumption_data = self.load_json_from_file(consumption_file)
                    
                    # Try to find matching cost file based on date range
                    matching_cost_data = None
                    for cost_file in cost_files:
                        cost_data = self.load_json_from_file(cost_file)
                        # Simple matching based on date range in query
                        if (consumption_data.get("query", {}).get("from") == cost_data.get("query", {}).get("from") and
                            consumption_data.get("query", {}).get("to") == cost_data.get("query", {}).get("to")):
                            matching_cost_data = cost_data
                            break
                    
                    # Merge and aggregate daily data
                    daily_data, metadata = self.merge_consumption_and_cost_daily(
                        consumption_data, 
                        matching_cost_data
                    )
                    
                    # Group by year
                    for date_str, day_data in daily_data.items():
                        year = date_str[:4]
                        
                        # If this date already exists, merge the data
                        if date_str in yearly_data[year]:
                            existing = yearly_data[year][date_str]
                            existing[f"{resource_type}_consumption"] = day_data["consumption_value"]
                            existing[f"{resource_type}_cost"] = day_data.get("cost_value")
                            existing[f"{resource_type}_consumption_count"] = day_data["consumption_count"]
                            if day_data.get("cost_count") is not None:
                                existing[f"{resource_type}_cost_count"] = day_data["cost_count"]
                        else:
                            # Create new entry
                            yearly_data[year][date_str] = {
                                "date": date_str,
                                f"{resource_type}_consumption": day_data["consumption_value"],
                                f"{resource_type}_cost": day_data.get("cost_value"),
                                f"{resource_type}_consumption_count": day_data["consumption_count"],
                            }
                            if day_data.get("cost_count") is not None:
                                yearly_data[year][date_str][f"{resource_type}_cost_count"] = day_data["cost_count"]
                        
                        # Add metadata
                        yearly_data[year][date_str].update({
                            f"{resource_type}_consumption_id": metadata["consumption_id"],
                            f"{resource_type}_consumption_name": metadata["consumption_name"],
                            f"{resource_type}_consumption_unit": metadata["consumption_unit"],
                            f"{resource_type}_consumption_classifier": metadata["consumption_classifier"],
                        })
                        
                        if "cost_id" in metadata:
                            yearly_data[year][date_str].update({
                                f"{resource_type}_cost_id": metadata["cost_id"],
                                f"{resource_type}_cost_name": metadata["cost_name"],
                                f"{resource_type}_cost_unit": metadata["cost_unit"],
                                f"{resource_type}_cost_classifier": metadata["cost_classifier"],
                            })
                    
                except Exception as e:
                    logger.error(f"Error processing {consumption_file}: {e}")
        
        # Include existing JSONL data if requested
        if include_existing_jsonl:
            processed_dir = Path("data/processed")
            if processed_dir.exists():
                logger.info(f"Including existing JSONL data from {processed_dir}")
                self._include_existing_jsonl_data(processed_dir, yearly_data)
        
        # Write yearly files
        output_files = []
        for year, year_data in yearly_data.items():
            output_file = self.output_dir / f"all_resources_{year}_daily.jsonl"
            
            with open(output_file, 'w') as f:
                # Sort by date and write
                for date_str in sorted(year_data.keys()):
                    day_entry = year_data[date_str]
                    f.write(json.dumps(day_entry) + '\n')
            
            logger.info(f"Created {output_file} with {len(year_data)} daily entries")
            output_files.append(str(output_file))
        
        return output_files
    
    def _include_existing_jsonl_data(
        self, 
        processed_dir: Path, 
        yearly_data: Dict[str, Dict[str, Dict[str, Any]]]
    ):
        """
        Include data from existing processed JSONL files into the yearly aggregates.
        """
        # Look for all_resources JSONL files
        for jsonl_file in processed_dir.glob("all_resources*.jsonl"):
            if "daily" in jsonl_file.name:
                continue  # Skip daily aggregates
            
            try:
                with open(jsonl_file, 'r') as f:
                    for line in f:
                        if not line.strip():
                            continue
                        
                        entry = json.loads(line)
                        
                        # Extract date from timestamp
                        timestamp = entry.get("timestamp")
                        if timestamp:
                            try:
                                time_seconds = timestamp / 1000 if timestamp > 9999999999 else timestamp
                                reading_date = datetime.fromtimestamp(time_seconds).date()
                                date_str = reading_date.isoformat()
                                year = date_str[:4]
                                
                                # Initialize year if not exists
                                if year not in yearly_data:
                                    yearly_data[year] = {}
                                
                                # Initialize date if not exists
                                if date_str not in yearly_data[year]:
                                    yearly_data[year][date_str] = {"date": date_str}
                                
                                # Add or sum values for each resource type
                                for key, value in entry.items():
                                    if key.endswith("_consumption") or key.endswith("_cost"):
                                        resource_prefix = key.rsplit("_", 1)[0]
                                        
                                        # Sum the values if already exists
                                        if key in yearly_data[year][date_str]:
                                            if value is not None:
                                                existing = yearly_data[year][date_str][key]
                                                yearly_data[year][date_str][key] = (existing or 0) + value
                                        else:
                                            yearly_data[year][date_str][key] = value
                                    elif key.endswith("_id") or key.endswith("_name") or key.endswith("_unit") or key.endswith("_classifier"):
                                        # Copy metadata as-is
                                        if key not in yearly_data[year][date_str]:
                                            yearly_data[year][date_str][key] = value
                                
                            except (ValueError, TypeError, OverflowError) as e:
                                logger.warning(f"Failed to process timestamp {timestamp}: {e}")
                        
            except Exception as e:
                logger.warning(f"Failed to process existing JSONL file {jsonl_file}: {e}")
    
    def convert_single_file_to_daily(
        self,
        file_path: Union[str, Path],
        output_file: Optional[Union[str, Path]] = None
    ) -> str:
        """
        Convert a single JSON file to daily aggregated JSONL format.
        """
        data = self.load_json_from_file(file_path)
        daily_data = self.aggregate_daily_data(data)
        
        resource_name = data.get("name", data.get("resource_name", "energy"))
        resource_type = self.extract_resource_type(resource_name)
        is_consumption = self.is_consumption_file(data)
        
        if output_file is None:
            file_type = "consumption" if is_consumption else "cost"
            output_file = self.output_dir / f"{resource_type}_{file_type}_daily.jsonl"
        else:
            output_file = Path(output_file)
        
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Prepare metadata
        metadata = {
            "resource_type": resource_type,
            "resource_id": data.get("resourceId", data.get("resource_id", "unknown")),
            "resource_name": data.get("name", data.get("resource_name", "energy")),
            "resource_unit": data.get("units", data.get("resource_unit", "unknown")),
            "resource_classifier": data.get("classifier", data.get("resource_classifier", "unknown")),
        }
        
        entries_written = 0
        with open(output_file, 'w') as f:
            for date_str in sorted(daily_data.keys()):
                day_data = daily_data[date_str]
                entry = {
                    "date": date_str,
                    "value": day_data["value"],
                    "reading_count": day_data["count"],
                    **metadata
                }
                f.write(json.dumps(entry) + '\n')
                entries_written += 1
        
        logger.info(f"Converted {entries_written} daily entries to JSONL format at {output_file}")
        return str(output_file)