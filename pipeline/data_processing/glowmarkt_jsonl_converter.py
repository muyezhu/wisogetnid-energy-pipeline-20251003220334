#!/usr/bin/env python
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Union, Any, Tuple

from pipeline.data_processing.jsonl_converter import EnergyDataConverter

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class GlowmarktJSONLConverter(EnergyDataConverter):

    def __init__(self, output_dir: Optional[str] = None):
        super().__init__(output_dir)
        self.output_dir = Path(output_dir) if output_dir else Path("data/processed/yearly_summary")
        os.makedirs(self.output_dir, exist_ok=True)

    def convert_glowmarkt_to_jsonl_by_year(
        self,
        directory: Union[str, Path] = "data/glowmarkt_api_raw",
    ) -> List[str]:
        directory = Path(directory)
        matching_file_pairs = self.find_matching_resource_files(directory)

        if not matching_file_pairs:
            logger.warning(f"No matching consumption-cost pairs found in {directory}")
            return []

        daily_data_by_year = {}

        for consumption_file, cost_file in matching_file_pairs:
            merged_readings, resource_metadata = self.merge_consumption_and_cost_data(consumption_file, cost_file)
            resource_type = resource_metadata["resource_type"]

            for _, reading in merged_readings.items():
                try:
                    dt = datetime.fromisoformat(reading["timestamp_iso"])
                    year = dt.year
                    date_str = dt.date().isoformat()

                    if year not in daily_data_by_year:
                        daily_data_by_year[year] = {}
                    
                    if date_str not in daily_data_by_year[year]:
                        daily_data_by_year[year][date_str] = {
                            "date": date_str,
                            "electricity_consumption_sum": 0.0,
                            "electricity_cost_sum": 0.0,
                            "gas_consumption_sum": 0.0,
                            "gas_cost_sum": 0.0,
                        }

                    if resource_type == "electricity":
                        daily_data_by_year[year][date_str]["electricity_consumption_sum"] += reading.get("consumption_value") or 0.0
                        daily_data_by_year[year][date_str]["electricity_cost_sum"] += reading.get("cost_value") or 0.0
                    elif resource_type == "gas":
                        daily_data_by_year[year][date_str]["gas_consumption_sum"] += reading.get("consumption_value") or 0.0
                        daily_data_by_year[year][date_str]["gas_cost_sum"] += reading.get("cost_value") or 0.0

                except (ValueError, TypeError) as e:
                    logger.warning(f"Skipping reading due to invalid timestamp or value: {reading} - {e}")
                    continue
        
        output_files = []
        for year, daily_data in daily_data_by_year.items():
            output_file = self.output_dir / f"{year}_summary.jsonl"
            output_files.append(str(output_file))
            
            with open(output_file, 'w') as f:
                for date_str in sorted(daily_data.keys()):
                    f.write(json.dumps(daily_data[date_str]) + '\n')
            
            logger.info(f"Successfully created yearly summary file: {output_file}")

        return output_files