# Tests

This directory contains unit and integration tests.

## Running Tests

```bash
# Run all tests
pytest tests/

# Run specific test file
pytest tests/test_xml_processor.py

# Run with verbose output
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=. --cov-report=html
```

## Test Files

- `test_xml_processor.py` - Tests for XML parsing and error injection
- `test_validator.py` - Tests for validation logic
- `test_integration.py` - Integration tests with example files

## Key Test Scenarios

1. **Pure-text vs Mixed-content**: Verify filtering works correctly
2. **Text Extraction**: Ensure `itertext()` gets all text
3. **Error Injection**: Test single and multiple error injection
4. **Validation**: Ensure invariant is checked correctly
5. **Position Finding**: Test text matching logic
6. **Edge Cases**: Unicode, repeated words, overlapping errors
