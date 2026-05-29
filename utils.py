"""
Utility functions for logging and metrics collection.
"""

import logging
import json
import time
from typing import Dict, Any
from pathlib import Path


def setup_logger(name: str = "xml_proofreader", level: int = logging.INFO) -> logging.Logger:
    """
    Setup and configure logger.
    
    Args:
        name: Logger name
        level: Logging level
        
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    # Avoid adding handlers multiple times
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    
    return logger


class MetricsCollector:
    """
    Collect and track processing metrics.
    """
    
    def __init__(self):
        """Initialize metrics collector."""
        self.metrics = {
            "total_paragraphs": 0,
            "paragraphs_processed": 0,
            "paragraphs_skipped": 0,
            "paragraphs_with_errors": 0,
            "total_errors_found": 0,
            "error_breakdown": {
                "spelling": 0,
                "grammar": 0,
                "punctuation": 0,
                "capitalization": 0,
                "styleguide": 0,
                "clarity": 0
            },
            "genai_api_calls": 0,
            "processing_time_seconds": 0.0,
            "estimated_cost_usd": 0.0
        }
        self.start_time = None
    
    def start_timer(self):
        """Start timing the processing."""
        self.start_time = time.time()
    
    def stop_timer(self):
        """Stop timing and record duration."""
        if self.start_time:
            self.metrics["processing_time_seconds"] = round(time.time() - self.start_time, 2)
    
    def add_paragraph(self, processed: bool = True):
        """
        Add a paragraph to metrics.
        
        Args:
            processed: True if processed, False if skipped
        """
        self.metrics["total_paragraphs"] += 1
        if processed:
            self.metrics["paragraphs_processed"] += 1
        else:
            self.metrics["paragraphs_skipped"] += 1
    
    def add_errors(self, errors: list):
        """
        Add errors to metrics.
        
        Args:
            errors: List of error dictionaries
        """
        if errors:
            self.metrics["paragraphs_with_errors"] += 1
            self.metrics["total_errors_found"] += len(errors)
            
            for error in errors:
                error_type = error.get("type", "unknown")
                if error_type in self.metrics["error_breakdown"]:
                    self.metrics["error_breakdown"][error_type] += 1
    
    def add_api_call(self):
        """Increment API call counter."""
        self.metrics["genai_api_calls"] += 1
    
    def estimate_cost(self, model: str = "gpt-4o-mini"):
        """
        Estimate API cost based on calls.
        Rough estimate: $0.0002 per call for gpt-4o-mini.
        
        Args:
            model: Model name used
        """
        # Very rough estimation
        cost_per_call = 0.0002
        self.metrics["estimated_cost_usd"] = round(
            self.metrics["genai_api_calls"] * cost_per_call, 4
        )
    
    def get_metrics(self) -> Dict[str, Any]:
        """
        Get current metrics.
        
        Returns:
            Dictionary of metrics
        """
        return self.metrics
    
    def save_metrics(self, output_path: Path):
        """
        Save metrics to JSON file.
        
        Args:
            output_path: Path to save metrics
        """
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(self.metrics, f, indent=2)
    
    def print_summary(self):
        """Print a summary of metrics."""
        print("\n" + "="*60)
        print("PROCESSING SUMMARY")
        print("="*60)
        print(f"Total paragraphs: {self.metrics['total_paragraphs']}")
        print(f"  - Processed: {self.metrics['paragraphs_processed']}")
        print(f"  - Skipped: {self.metrics['paragraphs_skipped']}")
        print(f"Paragraphs with errors: {self.metrics['paragraphs_with_errors']}")
        print(f"Total errors found: {self.metrics['total_errors_found']}")
        
        if self.metrics['total_errors_found'] > 0:
            print("\nError breakdown:")
            for error_type, count in self.metrics['error_breakdown'].items():
                if count > 0:
                    print(f"  - {error_type}: {count}")
        
        print(f"\nAPI calls made: {self.metrics['genai_api_calls']}")
        print(f"Processing time: {self.metrics['processing_time_seconds']}s")
        print(f"Estimated cost: ${self.metrics['estimated_cost_usd']}")
        print("="*60 + "\n")
