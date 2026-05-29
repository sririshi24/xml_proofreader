"""
Validator for ensuring text length invariance.

CRITICAL: This is the safety net that ensures XML modifications 
preserve the original text content (excluding error tags).
"""

from lxml import etree
from typing import List
import logging

logger = logging.getLogger("xml_proofreader")


class ValidationError(Exception):
    """Exception raised when validation fails."""
    pass


def validate_invariant(original_tree: etree._ElementTree, 
                      modified_tree: etree._ElementTree) -> bool:
    """
    Verify that text content is unchanged (excluding error tags).
    
    This is THE most critical safety mechanism. It ensures that:
    - All original text is preserved
    - No spaces, punctuation, or characters are lost
    - Only <error> tags are added
    
    Args:
        original_tree: Original XML tree (before modifications)
        modified_tree: Modified XML tree (after error injection)
        
    Returns:
        True if validation passes
        
    Raises:
        ValidationError: If text content doesn't match
    """
    original_paragraphs = original_tree.xpath('.//p')
    modified_paragraphs = modified_tree.xpath('.//p')
    
    if len(original_paragraphs) != len(modified_paragraphs):
        raise ValidationError(
            f"Paragraph count mismatch! "
            f"Original: {len(original_paragraphs)}, "
            f"Modified: {len(modified_paragraphs)}"
        )
    
    for i, (orig_p, mod_p) in enumerate(zip(original_paragraphs, modified_paragraphs)):
        # Extract complete text using itertext()
        original_text = "".join(orig_p.itertext())
        modified_text = "".join(mod_p.itertext())
        
        if original_text != modified_text:
            raise ValidationError(
                f"Text mismatch in paragraph {i + 1}!\n"
                f"Original: {original_text!r}\n"
                f"Modified: {modified_text!r}\n"
                f"This indicates corruption during error injection."
            )
    
    logger.info("✓ Validation passed: Text invariant preserved")
    return True


def validate_paragraph_text(original_text: str, 
                           paragraph_element: etree._Element) -> bool:
    """
    Validate a single paragraph element against original text.
    
    Args:
        original_text: Original paragraph text
        paragraph_element: Modified paragraph element
        
    Returns:
        True if validation passes
        
    Raises:
        ValidationError: If text doesn't match
    """
    modified_text = "".join(paragraph_element.itertext())
    
    if original_text != modified_text:
        raise ValidationError(
            f"Paragraph text mismatch!\n"
            f"Original: {original_text!r}\n"
            f"Modified: {modified_text!r}"
        )
    
    return True


def check_no_overlapping_errors(errors_with_positions: List[dict]) -> bool:
    """
    Check that no errors overlap in position.
    
    Args:
        errors_with_positions: List of error dicts with 'start' and 'end' keys
        
    Returns:
        True if no overlaps detected
        
    Raises:
        ValidationError: If overlapping errors are detected
    """
    # Sort by start position
    sorted_errors = sorted(errors_with_positions, key=lambda x: x['start'])
    
    for i in range(len(sorted_errors) - 1):
        current_end = sorted_errors[i]['end']
        next_start = sorted_errors[i + 1]['start']
        
        if current_end > next_start:
            raise ValidationError(
                f"Overlapping errors detected!\n"
                f"Error 1 ends at {current_end}, "
                f"Error 2 starts at {next_start}\n"
                f"Text 1: {sorted_errors[i].get('error', {}).get('incorrect_text')}\n"
                f"Text 2: {sorted_errors[i + 1].get('error', {}).get('incorrect_text')}"
            )
    
    return True
