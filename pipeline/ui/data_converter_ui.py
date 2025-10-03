#!/usr/bin/env python

from pathlib import Path

from pipeline.data_processing.glowmarkt_jsonl_converter import GlowmarktJSONLConverter
from pipeline.ui.base_ui import BaseUI
from pipeline.data_processing.jsonl_converter import EnergyDataConverter

class DataConverterUI(BaseUI):
    
    def __init__(self):
        super().__init__()
        self.data_dir = Path("data/glowmarkt_api_raw")
        self.output_dir = Path("data/processed")
        self.yearly_summary_output_dir = Path("data/processed/yearly_summary")

    def _get_directory_to_process(self):
        print("\nWhich directory contains the raw .json files?")
        print(f"1. Default: '{self.data_dir}'")
        print("2. Specify a different directory")
        
        choice = self.get_int_input("\nEnter your choice: ", 1, 2)
        
        if choice == 1:
            directory = self.data_dir
        else:
            directory_input = input("\nEnter the directory path: ")
            directory = Path(directory_input)
        
        if not directory.exists() or not directory.is_dir():
            print(f"\nError: '{directory}' is not a valid directory.")
            return None
        
        print(f"\nProcessing files in: {directory}")
        return directory

    def run_combine_all_resources(self):
        self.print_header("Combine All Resources into Single File")
        directory = self._get_directory_to_process()
        if not directory:
            return

        try:
            converter = EnergyDataConverter(output_dir=self.output_dir)
            combined_filepath = converter.combine_all_resources_into_single_file(directory)
            
            if not combined_filepath:
                print(f"\nNo matching resources found to combine in {directory}.")
                return
                
            print(f"\nAll resources successfully combined into JSONL format: {combined_filepath}")
            print("Each line contains data for all resource types (electricity, gas, etc.) for the same timestamp.")
        except Exception as e:
            print(f"\nError combining resources: {str(e)}")

    def run_create_yearly_summary(self):
        self.print_header("Create Yearly Summary from Glowmarkt Data")
        directory = self._get_directory_to_process()
        if not directory:
            return

        try:
            converter = GlowmarktJSONLConverter(output_dir=self.yearly_summary_output_dir)
            output_files = converter.convert_glowmarkt_to_jsonl_by_year(directory)
            
            if not output_files:
                print(f"\nNo data processed. No summary files created.")
                return
            
            print("\nYearly summary files created successfully:")
            for file_path in output_files:
                print(f" - {file_path}")
        except Exception as e:
            print(f"\nError creating yearly summary: {str(e)}")
    
    def run(self):
        while True:
            self.print_header("Data Converter Menu")
            print("1. Combine all resources into a single JSONL file")
            print("2. Create yearly summary from Glowmarkt data")
            print("0. Back to main menu")
            
            choice = self.get_int_input("\nEnter your choice: ", 0, 2)
            
            if choice == 1:
                self.run_combine_all_resources()
            elif choice == 2:
                self.run_create_yearly_summary()
            elif choice == 0:
                print("\nReturning to main menu...")
                break
            
            self.wait_for_enter()