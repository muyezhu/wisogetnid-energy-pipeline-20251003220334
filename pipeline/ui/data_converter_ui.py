#!/usr/bin/env python

from pathlib import Path

from pipeline.ui.base_ui import BaseUI
from pipeline.data_processing.jsonl_converter import EnergyDataConverter
from pipeline.data_processing.daily_aggregator import DailyAggregator

class DataConverterUI(BaseUI):
    
    def __init__(self):
        super().__init__()
        self.data_dir = Path("data/glowmarkt_api_raw")
        self.output_dir = Path("data/processed")
        self.daily_output_dir = Path("data/processed/daily")
    
    def combine_all_resources(self, directory=None):
        try:
            converter = EnergyDataConverter(output_dir=self.output_dir)
            
            # Use the provided directory or the default one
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
    
    def aggregate_to_daily_yearly(self, directory=None, include_existing=True):
        try:
            aggregator = DailyAggregator(output_dir=self.daily_output_dir)
            
            # Use the provided directory or the default one
            data_dir = Path(directory) if directory else self.data_dir
            
            print(f"\nProcessing directory: {data_dir}")
            if include_existing:
                print("Including existing processed JSONL data...")
            
            output_files = aggregator.process_directory_to_yearly_files(
                data_dir, 
                include_existing_jsonl=include_existing
            )
            
            if not output_files:
                print(f"\nNo data found to process in {data_dir}.")
                return None
            
            print(f"\nSuccessfully created {len(output_files)} yearly JSONL file(s) with daily summaries:")
            for file_path in output_files:
                print(f"  - {file_path}")
            
            print("\nEach line contains daily summed consumption and cost data.")
            print("Files are organized by year for easy analysis.")
            return output_files
        except Exception as e:
            print(f"Error aggregating to daily: {str(e)}")
            return None
    
    def run(self):
        self.print_header("Data Converter")
        
        print("\nSelect conversion type:")
        print("1. Combine all resources (original format - one line per reading)")
        print("2. Aggregate to daily summaries (new format - one line per day, organized by year)")
        print("3. Exit")
        
        conversion_choice = self.get_int_input("\nEnter your choice: ", 1, 3)
        
        if conversion_choice == 3:
            print("\nExiting...")
            return None
        
        # Ask for which directory to process
        print("\nWhich directory would you like to process?")
        print("1. Default directory (data/glowmarkt_api_raw)")
        print("2. Specify a different directory")
        
        dir_choice = self.get_int_input("\nEnter your choice: ", 1, 2)
        
        if dir_choice == 1:
            print(f"\nUsing default directory: {self.data_dir}")
            directory = self.data_dir
        else:
            directory_input = input("\nEnter the directory path: ")
            directory = Path(directory_input)
            
            if not directory.exists() or not directory.is_dir():
                print(f"\nError: {directory} is not a valid directory.")
                return None
        
        if conversion_choice == 1:
            print(f"\nCombining ALL resources from {directory} into a single file...")
            return self.combine_all_resources(directory)
        else:  # conversion_choice == 2
            print("\nInclude existing processed JSONL data in the aggregation?")
            print("1. Yes (recommended - combines new and existing data)")
            print("2. No (only process raw JSON files)")
            
            include_choice = self.get_int_input("\nEnter your choice: ", 1, 2)
            include_existing = (include_choice == 1)
            
            return self.aggregate_to_daily_yearly(directory, include_existing)