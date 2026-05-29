#!/usr/bin/env python3
"""
XML Proofreader - Main CLI Application

Production-grade XML proofreading using GenAI (OpenAI).
Maintains text-length invariance while injecting error corrections.
"""

import sys
import os
from pathlib import Path
from copy import deepcopy
import logging

import click
from dotenv import load_dotenv

# Import our modules
from xml_processor import (
    parse_xml, extract_p_elements, extract_text_from_p,
    get_processable_paragraphs, inject_multiple_errors, write_xml
)
from proofreader import Proofreader
from styleguide import load_styleguide, get_default_styleguide, format_styleguide_for_prompt
from validator import validate_invariant, ValidationError
from utils import setup_logger, MetricsCollector


# Load environment variables
load_dotenv()

# Setup logger
logger = setup_logger()


@click.command()
@click.option('--input', '-i', 'input_path', required=True, 
              type=click.Path(exists=True), 
              help='Input XML file path')
@click.option('--lang', '-l', 'language', required=True,
              help='Language code (BCP-47: en, fr, etc.)')
@click.option('--styleguide', '-s', 'styleguide_path', 
              type=click.Path(exists=True),
              help='Style guide .docx file (optional)')
@click.option('--output', '-o', 'output_path',
              type=click.Path(),
              help='Output file path (optional, defaults to <input>.corrected.xml)')
@click.option('--batch-size', '-b', 'batch_size',
              type=int, default=5,
              help='Batch size for API calls (default: 5)')
@click.option('--model', '-m', 'model',
              default='gpt-4o-mini',
              help='OpenAI model to use (default: gpt-4o-mini)')
@click.option('--verbose', '-v', is_flag=True,
              help='Enable verbose logging')
def main(input_path: str, 
         language: str, 
         styleguide_path: str,
         output_path: str,
         batch_size: int,
         model: str,
         verbose: bool):
    """
    XML Proofreader - Detect and mark errors in XML paragraphs using GenAI.
    
    Example:
        python main.py -i document.xml -l en -s styleguide.docx
    """
    # Set log level
    if verbose:
        logger.setLevel(logging.DEBUG)
    
    # Initialize metrics
    metrics = MetricsCollector()
    metrics.start_timer()
    
    logger.info("="*60)
    logger.info("XML PROOFREADER")
    logger.info("="*60)
    
    try:
        # Convert paths
        input_path = Path(input_path)
        
        # Determine output path
        if output_path:
            output_path = Path(output_path)
        else:
            output_path = input_path.parent / f"{input_path.stem}.corrected{input_path.suffix}"
        
        logger.info(f"Input: {input_path}")
        logger.info(f"Output: {output_path}")
        logger.info(f"Language: {language}")
        logger.info(f"Model: {model}")
        logger.info(f"Batch size: {batch_size}")
        
        # Get API key
        api_key = os.getenv('OPENAI_API_KEY')
        if not api_key:
            logger.error("OPENAI_API_KEY not found in environment")
            logger.error("Please set it in .env file or environment variables")
            sys.exit(1)
        
        # Load style guide
        if styleguide_path:
            styleguide_path = Path(styleguide_path)
            logger.info(f"Style guide: {styleguide_path}")
            styleguide = load_styleguide(styleguide_path)
        else:
            logger.info("No style guide provided, using default rules")
            styleguide = get_default_styleguide()
        
        style_guide_summary = format_styleguide_for_prompt(styleguide)
        
        # Parse XML
        logger.info("\n--- Step 1: Parse XML ---")
        original_tree = parse_xml(input_path)
        
        # Deep copy for modifications
        working_tree = deepcopy(original_tree)
        
        # Extract paragraphs
        logger.info("\n--- Step 2: Extract Paragraphs ---")
        all_p_elements = extract_p_elements(working_tree)
        logger.info(f"Found {len(all_p_elements)} total <p> elements")
        
        # Filter to processable paragraphs
        processable_paragraphs, skipped_count = get_processable_paragraphs(all_p_elements)
        
        # Don't set total_paragraphs here - it will be counted as we process
        metrics.metrics["paragraphs_skipped"] = skipped_count
        
        if not processable_paragraphs:
            logger.warning("No processable paragraphs found!")
            sys.exit(0)
        
        # Prepare paragraph data
        paragraph_data = []
        for idx, p_elem in enumerate(processable_paragraphs):
            text = extract_text_from_p(p_elem)
            paragraph_data.append((idx, p_elem, text))
            logger.debug(f"Paragraph {idx}: {text[:50]}...")
        
        # Initialize proofreader
        logger.info("\n--- Step 3: Initialize Proofreader ---")
        proofreader = Proofreader(api_key=api_key, model=model)
        
        # Proofread all paragraphs
        logger.info("\n--- Step 4: Proofread Paragraphs ---")
        all_errors = proofreader.proofread_all(
            paragraph_data,
            language,
            style_guide_summary,
            batch_size
        )
        
        # Update metrics for API calls
        num_batches = (len(paragraph_data) + batch_size - 1) // batch_size
        metrics.metrics["genai_api_calls"] = num_batches
        metrics.estimate_cost(model)
        
        # Inject errors
        logger.info("\n--- Step 5: Inject Error Tags ---")
        for para_idx, errors in all_errors.items():
            if errors:
                idx, p_elem, text = paragraph_data[para_idx]
                logger.info(f"Injecting {len(errors)} errors into paragraph {para_idx}")
                
                inject_multiple_errors(p_elem, errors, text)
                metrics.add_errors(errors)
                metrics.add_paragraph(processed=True)
            else:
                metrics.add_paragraph(processed=True)
        
        # Validate
        logger.info("\n--- Step 6: Validate Invariant ---")
        try:
            validate_invariant(original_tree, working_tree)
        except ValidationError as e:
            logger.error(f"VALIDATION FAILED: {e}")
            logger.error("XML was NOT saved to avoid corruption!")
            sys.exit(1)
        
        # Write output
        logger.info("\n--- Step 7: Write Output ---")
        write_xml(working_tree, output_path)
        
        # Stop timer and save metrics
        metrics.stop_timer()
        
        # Save metrics
        metrics_path = output_path.parent / f"{output_path.stem}_metrics.json"
        metrics.save_metrics(metrics_path)
        logger.info(f"Metrics saved to: {metrics_path}")
        
        # Print summary
        metrics.print_summary()
        
        logger.info("✓ Processing completed successfully!")
        
    except KeyboardInterrupt:
        logger.info("\nProcessing interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"ERROR: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
