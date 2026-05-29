"""
Tests for validator module.
"""

import pytest
from lxml import etree
from copy import deepcopy
from validator import (
    validate_invariant,
    validate_paragraph_text,
    check_no_overlapping_errors,
    ValidationError
)


def test_validate_invariant_success():
    """Test validation passes when text is unchanged."""
    original = etree.fromstring('<root><p>Hello world</p></root>')
    modified = deepcopy(original)
    
    # Add error tag but preserve text
    p = modified.xpath('.//p')[0]
    error = etree.Element("error")
    error.set("correction", "World")
    error.text = "world"
    error.tail = ""
    
    # Rebuild: "Hello " + error("world") + ""
    p.text = "Hello "
    p.append(error)
    
    # Should pass
    assert validate_invariant(original, modified) == True


def test_validate_invariant_fails_on_text_change():
    """Test validation fails when text is changed."""
    original = etree.fromstring('<root><p>Hello world</p></root>')
    modified = deepcopy(original)
    
    # Change text
    modified.xpath('.//p')[0].text = "Hi world"
    
    # Should fail
    with pytest.raises(ValidationError):
        validate_invariant(original, modified)


def test_validate_invariant_fails_on_missing_text():
    """Test validation fails when text is lost."""
    original = etree.fromstring('<root><p>Hello world</p></root>')
    modified = deepcopy(original)
    
    # Lose part of text
    modified.xpath('.//p')[0].text = "Hello"
    
    # Should fail
    with pytest.raises(ValidationError):
        validate_invariant(original, modified)


def test_validate_paragraph_text_success():
    """Test paragraph validation success."""
    original_text = "Hello world"
    p = etree.fromstring('<p>Hello world</p>')
    
    assert validate_paragraph_text(original_text, p) == True


def test_validate_paragraph_text_fails():
    """Test paragraph validation fails on mismatch."""
    original_text = "Hello world"
    p = etree.fromstring('<p>Hi world</p>')
    
    with pytest.raises(ValidationError):
        validate_paragraph_text(original_text, p)


def test_check_no_overlapping_errors_success():
    """Test overlapping check passes for non-overlapping errors."""
    errors = [
        {'start': 0, 'end': 5},
        {'start': 10, 'end': 15},
        {'start': 20, 'end': 25}
    ]
    
    assert check_no_overlapping_errors(errors) == True


def test_check_no_overlapping_errors_fails():
    """Test overlapping check fails for overlapping errors."""
    errors = [
        {'start': 0, 'end': 10},
        {'start': 5, 'end': 15}  # Overlaps with first
    ]
    
    with pytest.raises(ValidationError):
        check_no_overlapping_errors(errors)


def test_check_adjacent_errors_allowed():
    """Test that adjacent (but not overlapping) errors are allowed."""
    errors = [
        {'start': 0, 'end': 5},
        {'start': 5, 'end': 10}  # Starts where previous ends
    ]
    
    # Should pass - not overlapping
    assert check_no_overlapping_errors(errors) == True


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
