"""
Integration test - process example files.
"""

import pytest
from pathlib import Path
from lxml import etree
from copy import deepcopy

from xml_processor import (
    parse_xml, extract_p_elements, extract_text_from_p,
    get_processable_paragraphs, inject_multiple_errors
)
from validator import validate_invariant


def test_example_input_exists():
    """Test that example input file exists."""
    example_input = Path(__file__).parent.parent / "instructions" / "example_input.xml"
    assert example_input.exists(), "example_input.xml not found"


def test_parse_example_input():
    """Test parsing example input file."""
    example_input = Path(__file__).parent.parent / "instructions" / "example_input.xml"
    
    tree = parse_xml(example_input)
    assert tree is not None
    
    p_elements = extract_p_elements(tree)
    assert len(p_elements) > 0


def test_process_example_with_mock_errors():
    """Test processing example file with mock errors."""
    example_input = Path(__file__).parent.parent / "instructions" / "example_input.xml"
    
    # Parse
    original_tree = parse_xml(example_input)
    working_tree = deepcopy(original_tree)
    
    # Extract paragraphs
    all_p = extract_p_elements(working_tree)
    processable, skipped = get_processable_paragraphs(all_p)
    
    assert len(processable) > 0
    
    # Mock inject error into first paragraph
    if processable:
        first_p = processable[0]
        text = extract_text_from_p(first_p)
        
        # Find "committe" if it exists
        if "committe" in text:
            mock_errors = [
                {
                    'incorrect_text': 'committe',
                    'correction': 'committee',
                    'type': 'spelling',
                    'reason': 'Test'
                }
            ]
            inject_multiple_errors(first_p, mock_errors, text)
    
    # Validate
    validate_invariant(original_tree, working_tree)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
