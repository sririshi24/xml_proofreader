"""
Tests for XML processor module.
"""

import pytest
from lxml import etree
from xml_processor import (
    extract_text_from_p,
    is_pure_text_paragraph,
    find_text_position,
    inject_multiple_errors
)


def test_extract_text_from_pure_text_paragraph():
    """Test text extraction from pure-text paragraph."""
    xml_str = '<p>Hello world</p>'
    p = etree.fromstring(xml_str)
    
    text = extract_text_from_p(p)
    assert text == "Hello world"


def test_extract_text_from_mixed_content():
    """Test text extraction from mixed-content paragraph."""
    xml_str = '<p>Hello <b>world</b> john.</p>'
    p = etree.fromstring(xml_str)
    
    # itertext() should get ALL text
    text = extract_text_from_p(p)
    assert text == "Hello world john."


def test_is_pure_text_paragraph():
    """Test pure-text detection."""
    pure_text = etree.fromstring('<p>Hello john.</p>')
    mixed = etree.fromstring('<p>Hello <b>world</b>.</p>')
    
    assert is_pure_text_paragraph(pure_text) == True
    assert is_pure_text_paragraph(mixed) == False


def test_find_text_position():
    """Test finding text position in paragraph."""
    text = "The committee has decided to postpone the meeting."
    
    # Find unique text
    position = find_text_position(text, "committee")
    assert position == (4, 13)
    
    # Find at start
    position = find_text_position(text, "The")
    assert position == (0, 3)
    
    # Not found
    position = find_text_position(text, "xyz")
    assert position is None


def test_inject_single_error():
    """Test injecting a single error."""
    p = etree.fromstring('<p>The committe has decided.</p>')
    original_text = extract_text_from_p(p)
    
    errors = [
        {
            'incorrect_text': 'committe',
            'correction': 'committee',
            'type': 'spelling',
            'reason': 'Misspelled word'
        }
    ]
    
    inject_multiple_errors(p, errors, original_text)
    
    # Check structure
    assert p.text == "The "
    assert len(p) == 1  # One child (error element)
    assert p[0].tag == "error"
    assert p[0].text == "committe"
    assert p[0].get("correction") == "committee"
    assert p[0].tail == " has decided."
    
    # Check invariant preserved
    final_text = extract_text_from_p(p)
    assert final_text == original_text


def test_inject_multiple_errors():
    """Test injecting multiple errors."""
    p = etree.fromstring('<p>The committe has decided untill next wednesday.</p>')
    original_text = extract_text_from_p(p)
    
    errors = [
        {
            'incorrect_text': 'committe',
            'correction': 'committee',
            'type': 'spelling',
            'reason': 'Misspelled'
        },
        {
            'incorrect_text': 'untill',
            'correction': 'until',
            'type': 'spelling',
            'reason': 'Misspelled'
        },
        {
            'incorrect_text': 'wednesday',
            'correction': 'Wednesday',
            'type': 'capitalization',
            'reason': 'Day name'
        }
    ]
    
    inject_multiple_errors(p, errors, original_text)
    
    # Check we have 3 error elements
    error_elems = p.xpath('.//error')
    assert len(error_elems) == 3
    
    # Check invariant preserved
    final_text = extract_text_from_p(p)
    assert final_text == original_text


def test_inject_errors_maintains_order():
    """Test that errors are injected in correct order."""
    p = etree.fromstring('<p>john smith works at new york office.</p>')
    original_text = extract_text_from_p(p)
    
    errors = [
        {
            'incorrect_text': 'john',
            'correction': 'John',
            'type': 'capitalization',
            'reason': 'Proper name'
        },
        {
            'incorrect_text': 'new york',
            'correction': 'New York',
            'type': 'capitalization',
            'reason': 'Place name'
        }
    ]
    
    inject_multiple_errors(p, errors, original_text)
    
    # Get all text nodes in order
    all_text = []
    if p.text:
        all_text.append(p.text)
    for child in p:
        if child.text:
            all_text.append(child.text)
        if child.tail:
            all_text.append(child.tail)
    
    combined = "".join(all_text)
    assert combined == original_text


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
