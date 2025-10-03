#!/usr/bin/env python

from pathlib import Path
from typing import Optional

from pipeline.ui.base_ui import BaseUI
from pipeline.data_processing.jsonl_converter import EnergyDataConverter
from pipeline.data_processing.glowmarkt_daily_converter import GlowmarktDailyJSONLConverter


class DataConverterUI(BaseUI):

    def __init__(self):
        super().__init__()
        self.data_dir = Path("data/glowmarkt_api_raw")
        self.output_dir = Path("data/processed")

    def combine_all_resources(self, directory: Optional[Path] = None):
        try:
            converter = EnergyDataConverter(output_dir=self.output_dir)

            data_dir = Path(directory) if directory else self.data_dir

            combined_filepath = converter.combine_all_resources_into_single_file(data_dir)

            if not combined_filepath:
                print(f"\nNo matching resources found to combine in {data_dir}.")
                return None

            print(f"\nAll resources successfully combined into JSONL format: {combined_filepath}")
            print("Each line contains data for all resource types (electricity, gas, etc.) for the same timestamp.")
            return combined_filepath
        except Exception as e:
            print(f"Error combining resources: {str(e)}")
            return None

    def convert_daily_summaries(self, directory: Optional[Path] = None):
        try:
            converter = GlowmarktDailyJSONLConverter(output_dir=self.output_dir)
            data_dir = Path(directory) if directory else self.data_dir

            output_files = converter.convert_directory(data_dir)

            if not output_files:
                print(f"\nNo daily data generated from {data_dir}.")
                return []

            print("\nDaily aggregates written:")
            for path in output_files:
                print(f" - {path}")

            print("Each line represents the total consumption and cost per resource for a single day.")
            return output_files
        except Exception as e:
            print(f"Error converting daily summaries: {str(e)}")
            return []

    def _select_directory(self) -> Optional[Path]:
        print("\nWhich directory would you like to process?")
        print("1. Default directory (data/glowmarkt_api_raw)")
        print("2. Specify a different directory")

        choice = self.get_int_input("\nEnter your choice: ", 1, 2)

        if choice == 1:
            print(f"\nUsing default directory: {self.data_dir}")
            return self.data_dir

        directory_input = input("\nEnter the directory path: ")
        directory = Path(directory_input)

        if not directory.exists() or not directory.is_dir():
            print(f"\nError: {directory} is not a valid directory.")
            return None

        return directory

    def run(self):
        self.print_header("Data Converter")

        print("\nWhich conversion would you like to run?")
        print("1. Combine all resources into a single JSONL file")
        print("2. Create yearly daily JSONL files")

        conversion_choice = self.get_int_input("\nEnter your choice: ", 1, 2)

        directory = self._select_directory()
        if directory is None:
            return None

        if conversion_choice == 1:
            print(f"\nCombining ALL resources from {directory} into a single file...")
            return self.combine_all_resources(directory)

        print(f"\nConverting data from {directory} into yearly daily JSONL files...")
        return self.convert_daily_summaries(directory)