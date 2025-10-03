#!/usr/bin/env python

"""Utilities for aggregating Glowmarkt API exports into yearly JSONL files."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .jsonl_converter import EnergyDataConverter

logger = logging.getLogger(__name__)


class GlowmarktDailyJSONLConverter:
    """Aggregate raw Glowmarkt API files into daily JSONL summaries.

    The converter groups readings by day and writes a single JSONL file per
    calendar year. Each line in the output represents the summed consumption and
    cost for one day. Existing yearly JSONL files are re-loaded so that the
    resulting output always contains every processed day for that year.
    """

    def __init__(self, output_dir: Optional[Path] = None) -> None:
        self.output_dir = Path(output_dir) if output_dir else Path("data/processed")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._base_converter = EnergyDataConverter(output_dir=self.output_dir)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def convert_directory(self, directory: Optional[Path] = None) -> List[str]:
        """Convert a directory of raw files into yearly JSONL files."""

        directory = Path(directory) if directory else Path("data/glowmarkt_api_raw")

        matching_files = self._base_converter.find_matching_resource_files(directory)
        if not matching_files:
            logger.info("No matching consumption/cost file pairs found in %s", directory)

        aggregated_values: Dict[int, Dict[str, Dict[str, float]]] = defaultdict(dict)
        year_metadata: Dict[int, Dict[str, Dict[str, str]]] = defaultdict(dict)

        for consumption_file, cost_file in matching_files:
            daily_values, metadata_by_day = self._aggregate_file_pair(consumption_file, cost_file)

            for year, values_by_date in daily_values.items():
                aggregated_values_for_year = aggregated_values[year]
                for date_key, payload in values_by_date.items():
                    if date_key not in aggregated_values_for_year:
                        aggregated_values_for_year[date_key] = payload
                    else:
                        # Merge values by summing the readings per resource type.
                        existing = aggregated_values_for_year[date_key]
                        for key, value in payload.items():
                            if key.endswith("_consumption") or key.endswith("_cost"):
                                existing[key] = existing.get(key, 0.0) + float(value)
                            else:
                                existing[key] = payload[key]

            for year, metadata in metadata_by_day.items():
                year_metadata[year].update(metadata)

        output_files: List[str] = []

        for year in sorted(set(aggregated_values) | set(year_metadata)):
            existing_entries, existing_metadata = self._load_existing_year_file(year)

            combined_entries = dict(existing_entries)
            combined_entries.update(aggregated_values.get(year, {}))

            metadata = {resource: dict(values) for resource, values in existing_metadata.items()}
            for resource_type, resource_metadata in year_metadata.get(year, {}).items():
                metadata.setdefault(resource_type, {}).update(resource_metadata)

            if not combined_entries:
                logger.info("No aggregated data available for year %s", year)
                continue

            output_path = self._write_year_file(year, combined_entries, metadata)
            output_files.append(str(output_path))

        return output_files

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _aggregate_file_pair(
        self,
        consumption_file: Path,
        cost_file: Path,
    ) -> Tuple[Dict[int, Dict[str, Dict[str, float]]], Dict[int, Dict[str, Dict[str, str]]]]:
        merged_readings, resource_metadata = self._base_converter.merge_consumption_and_cost_data(
            consumption_file,
            cost_file,
        )

        resource_type = resource_metadata["resource_type"]
        daily_values: Dict[int, Dict[str, Dict[str, float]]] = defaultdict(dict)
        metadata_by_year: Dict[int, Dict[str, Dict[str, str]]] = defaultdict(dict)

        for reading in merged_readings.values():
            day = self._timestamp_to_day(reading.get("timestamp"))
            if day is None:
                continue

            year = day.year
            date_key = day.isoformat()
            midnight_payload = self._day_payload(day)

            entry = daily_values[year].setdefault(date_key, midnight_payload.copy())

            consumption_value = reading.get("consumption_value") or 0.0
            cost_value = reading.get("cost_value") or 0.0

            consumption_key = f"{resource_type}_consumption"
            cost_key = f"{resource_type}_cost"

            entry[consumption_key] = entry.get(consumption_key, 0.0) + float(consumption_value)
            entry[cost_key] = entry.get(cost_key, 0.0) + float(cost_value)

        if daily_values:
            metadata_by_year = {
                year: {resource_type: resource_metadata}
                for year in daily_values
            }

        return daily_values, metadata_by_year

    def _timestamp_to_day(self, timestamp) -> Optional[datetime.date]:
        if timestamp is None:
            return None

        dt: Optional[datetime] = None

        if isinstance(timestamp, (int, float)):
            seconds = timestamp / 1000 if timestamp > 9_999_999_999 else timestamp
            dt = datetime.fromtimestamp(seconds, tz=timezone.utc)
        elif isinstance(timestamp, str):
            try:
                dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                else:
                    dt = dt.astimezone(timezone.utc)
            except ValueError:
                logger.debug("Unable to parse timestamp string '%s'", timestamp)
                return None

        if dt is None:
            return None

        return dt.date()

    def _day_payload(self, day: datetime.date) -> Dict[str, float]:
        midnight = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        return {
            "timestamp": int(midnight.timestamp()),
            "timestamp_iso": midnight.replace(tzinfo=None).isoformat(),
        }

    def _load_existing_year_file(
        self, year: int
    ) -> Tuple[Dict[str, Dict[str, float]], Dict[str, Dict[str, str]]]:
        path = self.output_dir / f"all_resources_daily_{year}.jsonl"
        if not path.exists():
            return {}, {}

        entries: Dict[str, Dict[str, float]] = {}
        metadata: Dict[str, Dict[str, str]] = {}

        with open(path, "r") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue

                data = json.loads(line)
                timestamp_iso = data.get("timestamp_iso")
                if not timestamp_iso:
                    continue

                date_key = timestamp_iso.split("T", 1)[0]
                entry_payload = {
                    key: data[key]
                    for key in ("timestamp", "timestamp_iso")
                    if key in data
                }

                for key, value in data.items():
                    if key.endswith("_consumption") or key.endswith("_cost"):
                        entry_payload[key] = value

                entries[date_key] = entry_payload

                for suffix, meta_key in (
                    ("_consumption_id", "consumption_id"),
                    ("_consumption_name", "consumption_name"),
                    ("_consumption_unit", "consumption_unit"),
                    ("_consumption_classifier", "consumption_classifier"),
                    ("_cost_id", "cost_id"),
                    ("_cost_name", "cost_name"),
                    ("_cost_unit", "cost_unit"),
                    ("_cost_classifier", "cost_classifier"),
                ):
                    for key, value in data.items():
                        if key.endswith(suffix):
                            resource_type = key[: -len(suffix)]
                            metadata.setdefault(resource_type, {})[meta_key] = value

        return entries, metadata

    def _write_year_file(
        self,
        year: int,
        entries: Dict[str, Dict[str, float]],
        resource_metadata: Dict[str, Dict[str, str]],
    ) -> Path:
        output_path = self.output_dir / f"all_resources_daily_{year}.jsonl"

        sorted_dates = sorted(entries.keys())

        metadata_payload = {
            "period": "P1D",
            "from_date": f"{sorted_dates[0]}T00:00:00",
            "to_date": f"{sorted_dates[-1]}T23:59:59",
        }

        for resource_type, meta in resource_metadata.items():
            metadata_payload[f"{resource_type}_consumption_id"] = meta.get("consumption_id")
            metadata_payload[f"{resource_type}_consumption_name"] = meta.get("consumption_name")
            metadata_payload[f"{resource_type}_consumption_unit"] = meta.get("consumption_unit")
            metadata_payload[f"{resource_type}_consumption_classifier"] = meta.get("consumption_classifier")
            metadata_payload[f"{resource_type}_cost_id"] = meta.get("cost_id")
            metadata_payload[f"{resource_type}_cost_name"] = meta.get("cost_name")
            metadata_payload[f"{resource_type}_cost_unit"] = meta.get("cost_unit")
            metadata_payload[f"{resource_type}_cost_classifier"] = meta.get("cost_classifier")

        with open(output_path, "w") as handle:
            for date_key in sorted_dates:
                entry = entries[date_key]
                payload = {
                    **metadata_payload,
                    **entry,
                }
                handle.write(json.dumps(payload) + "\n")

        logger.info("Wrote daily aggregation for %s with %s entries", year, len(sorted_dates))
        return output_path


__all__ = ["GlowmarktDailyJSONLConverter"]

