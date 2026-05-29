"""
Style guide loader and parser.

Simplified approach: Extract text from .docx and summarize for LLM prompt.
No complex regex building - let the LLM interpret the rules.
"""

from pathlib import Path
from typing import Optional, Dict
import logging

try:
    from docx import Document
except ImportError:
    Document = None

logger = logging.getLogger("xml_proofreader")


def load_styleguide(docx_path: Path, max_rules: int = 20) -> Dict[str, str]:
    """
    Load and parse style guide from .docx file.
    
    Extracts first N paragraphs as a summary for the LLM prompt.
    Simple but effective approach - LLM interprets the rules.
    
    Args:
        docx_path: Path to .docx style guide file
        max_rules: Maximum number of rules/paragraphs to extract
        
    Returns:
        Dictionary with 'summary' key containing style guide text
    """
    if Document is None:
        raise ImportError(
            "python-docx is not installed. "
            "Install it with: pip install python-docx"
        )
    
    if not docx_path.exists():
        logger.warning(f"Style guide not found: {docx_path}")
        return {"summary": "Standard English grammar and spelling rules."}
    
    try:
        doc = Document(docx_path)
        
        # Extract non-empty paragraphs
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        
        if not paragraphs:
            logger.warning(f"No text found in style guide: {docx_path}")
            return {"summary": "Standard English grammar and spelling rules."}
        
        # Take first N paragraphs
        summary_paragraphs = paragraphs[:max_rules]
        summary = "\n".join(summary_paragraphs)
        
        logger.info(f"Loaded style guide with {len(summary_paragraphs)} rules from {docx_path.name}")
        
        return {
            "summary": summary,
            "total_rules": len(paragraphs),
            "rules_used": len(summary_paragraphs)
        }
        
    except Exception as e:
        logger.error(f"Error loading style guide: {e}")
        return {"summary": "Standard English grammar and spelling rules."}


def get_default_styleguide() -> Dict[str, str]:
    """
    Get default style guide when no file is provided.
    
    Returns:
        Dictionary with default style guide summary
    """
    default_rules = """Standard English grammar, spelling, and punctuation rules:
- Capitalize proper nouns (names, places, days, months)
- Correct spelling according to standard dictionary
- Use correct punctuation and grammar
- Ensure sentence clarity and readability
"""
    
    return {
        "summary": default_rules.strip(),
        "total_rules": 0,
        "rules_used": 0
    }


def format_styleguide_for_prompt(styleguide: Dict[str, str]) -> str:
    """
    Format style guide for inclusion in LLM prompt.
    
    Args:
        styleguide: Style guide dictionary from load_styleguide()
        
    Returns:
        Formatted string for prompt
    """
    return styleguide.get("summary", "Standard English grammar and spelling rules.")
