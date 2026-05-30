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
    get_processable_paragraphs, inject_multiple_errors, write_xml,
    find_text_position
)
from proofreader import Proofreader
from styleguide import load_styleguide, get_default_styleguide, format_styleguide_for_prompt
from validator import validate_invariant, ValidationError
from utils import setup_logger, MetricsCollector

# Try to import semantic retriever (optional, graceful fallback)
try:
    from styleguide_retriever import StyleGuideRetriever
    RETRIEVER_AVAILABLE = True
except ImportError:
    RETRIEVER_AVAILABLE = False
    logger_temp = logging.getLogger("xml_proofreader")
    logger_temp.warning("StyleGuideRetriever not available (missing dependencies)")
    logger_temp.warning("Falling back to full style guide approach")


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
@click.option('--no-rag', is_flag=True,
              help='Disable RAG semantic retrieval and use full style guide instead')
@click.option('--verbose', '-v', is_flag=True,
              help='Enable verbose logging')
def main(input_path: str, 
         language: str, 
         styleguide_path: str,
         output_path: str,
         batch_size: int,
         model: str,
         no_rag: bool,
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
        
        # Initialize retriever or load style guide
        retriever = None
        style_guide_summary = None
        
        # RAG is now the default (use --no-rag to disable)
        use_rag = not no_rag
        
        if use_rag:
            # Use RAG-based semantic retrieval (DEFAULT)
            if not RETRIEVER_AVAILABLE:
                logger.warning("RAG dependencies not available, falling back to full style guide")
                logger.warning("Install RAG support with: pip install sentence-transformers faiss-cpu")
                use_rag = False
            else:
                logger.info("\n--- Style Guide: RAG Semantic Retrieval (Default) ---")
            if styleguide_path:
                styleguide_path = Path(styleguide_path)
                logger.info(f"Style guide: {styleguide_path}")
                logger.info("Initializing semantic retriever...")
                retriever = StyleGuideRetriever(styleguide_path)
            else:
                logger.info("No style guide provided, using default rules with RAG")
                retriever = StyleGuideRetriever()
            
                stats = retriever.get_stats()
                logger.info(f"✓ Loaded {stats['total_rules']} rules")
                logger.info(f"✓ Model: {stats['model']} ({stats['dimension']} dims)")
                logger.info(f"✓ Retrieval mode: Batch-level (top 10 rules per batch)")
        
        if not use_rag:
            # Use traditional full style guide approach (fallback or --no-rag)
            logger.info("\n--- Style Guide: Traditional Approach (Full Guide) ---")
            if styleguide_path:
                styleguide_path = Path(styleguide_path)
                logger.info(f"Style guide: {styleguide_path}")
                styleguide = load_styleguide(styleguide_path)
            else:
                logger.info("No style guide provided, using default rules")
                styleguide = get_default_styleguide()
            
            style_guide_summary = format_styleguide_for_prompt(styleguide)
            logger.info(f"✓ Loaded style guide (~{len(style_guide_summary)//4} tokens)")
        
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
        proofreader = Proofreader(api_key=api_key, model=model, retriever=retriever)
        
        # Proofread all paragraphs
        logger.info("\n--- Step 4: Proofread Paragraphs ---")
        all_errors = proofreader.proofread_all(
            paragraph_data,
            language,
            style_guide_summary,  # Will be None if using RAG
            batch_size
        )
        
        # Update metrics for API calls
        num_batches = (len(paragraph_data) + batch_size - 1) // batch_size
        metrics.metrics["genai_api_calls"] = num_batches
        metrics.estimate_cost(model)
        
        # Validate no overlapping errors
        logger.info("\n--- Step 5: Validate No Overlapping Errors ---")
        for para_idx, errors in all_errors.items():
            if len(errors) > 1:
                idx, p_elem, text = paragraph_data[para_idx]
                
                # Find positions for all errors and map to original error objects
                errors_with_pos = []
                for err_idx, error in enumerate(errors):
                    position = find_text_position(text, error['incorrect_text'])
                    if position:
                        errors_with_pos.append({
                            'start': position[0],
                            'end': position[1],
                            'length': position[1] - position[0],
                            'incorrect_text': error['incorrect_text'],
                            'original_index': err_idx,
                            'error_obj': error
                        })
                
                # Check for overlaps and remove shorter ones
                if len(errors_with_pos) > 1:
                    sorted_errors = sorted(errors_with_pos, key=lambda x: x['start'])
                    indices_to_remove = set()
                    
                    for i in range(len(sorted_errors) - 1):
                        current_end = sorted_errors[i]['end']
                        next_start = sorted_errors[i + 1]['start']
                        
                        if current_end > next_start:
                            # Overlap detected - remove the shorter one
                            current_len = sorted_errors[i]['length']
                            next_len = sorted_errors[i + 1]['length']
                            
                            if current_len >= next_len:
                                # Keep current (longer/equal), remove next (shorter)
                                to_remove = sorted_errors[i + 1]
                                to_keep = sorted_errors[i]
                            else:
                                # Keep next (longer), remove current (shorter)
                                to_remove = sorted_errors[i]
                                to_keep = sorted_errors[i + 1]
                            
                            indices_to_remove.add(to_remove['original_index'])
                            
                            logger.warning(
                                f"\nOVERLAPPING ERRORS detected in paragraph {para_idx}:\n"
                                f"  Keep:   '{to_keep['incorrect_text']}' (pos {to_keep['start']}-{to_keep['end']}, length {to_keep['length']})\n"
                                f"  Remove: '{to_remove['incorrect_text']}' (pos {to_remove['start']}-{to_remove['end']}, length {to_remove['length']})\n"
                                f"  → Removing shorter/redundant correction to prevent corruption."
                            )
                    
                    # Filter out overlapping errors
                    if indices_to_remove:
                        filtered_errors = [e for i, e in enumerate(errors) if i not in indices_to_remove]
                        all_errors[para_idx] = filtered_errors
                        logger.info(f"  Paragraph {para_idx}: Kept {len(filtered_errors)}/{len(errors)} corrections")
        
        logger.info("✓ Overlap validation completed")
        
        # Inject errors
        logger.info("\n--- Step 6: Inject Error Tags ---")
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
        logger.info("\n--- Step 7: Validate Invariant ---")
        try:
            validate_invariant(original_tree, working_tree)
        except ValidationError as e:
            logger.error(f"VALIDATION FAILED: {e}")
            logger.error("XML was NOT saved to avoid corruption!")
            sys.exit(1)
        
        # Write output
        logger.info("\n--- Step 8: Write Output ---")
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
