# XML Proofreader

A CLI application that uses OpenAI models to detect and mark errors in XML paragraph elements while preserving the original text. The tool injects `<error>` tags with corrections without modifying the original text content.

## Overview

This application:
- Parses XML documents and extracts `<p>` (paragraph) elements
- Uses OpenAI's GPT models to detect spelling, grammar, punctuation, capitalization, and style guide errors
- Injects `<error>` tags with corrections while preserving the original incorrect text
- Maintains **strict text-length invariance** - no characters are added, removed, or changed outside of error tags
- Outputs a new `.corrected.xml` file with marked errors
- Provides detailed metrics on processing time, errors found, and API costs

## Key Features

✅ **Text Invariance** - Original text preserved byte-for-byte (excluding error tags)  
✅ **Semantic Style-Guide Retrieval** - Sends only relevant style-guide rules to reduce prompt size  
✅ **Locale-Aware** - Follows BCP-47 locale conventions (dates, numbers, punctuation)  
✅ **Batch Processing** - Processes multiple paragraphs per API call  
✅ **Validation** - Verifies text invariance before saving output  
✅ **Custom Style Guides** - Accepts .docx style guide documents

## Assumptions

- Style guides are provided as .docx documents
- Only `<p>` elements require proofreading
- Paragraphs containing nested XML tags (mixed content) are skipped
- OpenAI API access is available via API key

## Known Limitations

- **Mixed-content paragraphs** (containing nested `<b>`, `<i>`, etc.) are skipped to avoid structural corruption
- ** Retrival accuracy** This may miss some rules as this needs to be tested and tuned iteratively for best result
- ** LLM response accuracy** With less tuning this may produce wrong results , as we need to optmize the promt with more evaluation 

## Design Rationale

The main challenge was incorporating large style guides efficiently.

Rather than sending the entire style guide to the LLM for every paragraph batch, the application uses semantic retrieval (embeddings + FAISS) to select only the most relevant style-guide rules. This reduces prompt size while keeping the proofreading process aligned with the provided editorial guidance.

A validation step verifies that the output preserves the original paragraph text and only introduces `<error>` tags.

## Installation

### Prerequisites
- Python 3.8 or higher
- OpenAI API key

### Setup

```bash
# Clone or download the project
cd xml_proofreader

# Install dependencies (includes RAG retrieval support)
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```

**Note**: First run will download a 22MB embedding model for RAG retrieval (~5 seconds).

## Usage

### Basic Usage

```bash
python main.py --input document.xml --lang en
```

### With Style Guide

```bash
python main.py --input document.xml --lang en --styleguide styleguide.docx
```

### Full Options

```bash
python main.py \
  --input document.xml \
  --lang en \
  --styleguide styleguide.docx \
  --output corrected_document.xml \
  --batch-size 5 \
  --model gpt-4o-mini \
  --verbose
```

### Command-Line Options

| Option | Short | Description | Default |
|--------|-------|-------------|---------|
| `--input` | `-i` | Input XML file path (required) | - |
| `--lang` | `-l` | Language code (required, BCP-47: en, fr, en-GB) | - |
| `--styleguide` | `-s` | Style guide .docx file (optional) | None |
| `--output` | `-o` | Output file path | `<input>.corrected.xml` |
| `--batch-size` | `-b` | Paragraphs per API call | 5 |
| `--model` | `-m` | OpenAI model to use | gpt-4o-mini |
| `--no-rag` | | Disable RAG semantic retrieval, use full style guide | False |
| `--verbose` | `-v` | Enable verbose logging | False |

## Example

### Input XML
```xml
<?xml version="1.0" encoding="UTF-8"?>
<document>
  <body>
    <p>The committe has decided to postpone the meeting untill next wednesday.</p>
  </body>
</document>
```

### Output XML
```xml
<?xml version="1.0" encoding="UTF-8"?>
<document>
  <body>
    <p>The <error type="spelling" correction="committee" reason="Misspelled word">committe</error> has decided to postpone the meeting <error type="spelling" correction="until" reason="Misspelled word">untill</error> next <error type="capitalization" correction="Wednesday" reason="Days of the week should be capitalized">wednesday</error>.</p>
  </body>
</document>
```

### Metrics Output
```json
{
  "total_paragraphs": 4,
  "paragraphs_processed": 4,
  "paragraphs_skipped": 0,
  "paragraphs_with_errors": 3,
  "total_errors_found": 12,
  "error_breakdown": {
    "spelling": 4,
    "capitalization": 3,
    "styleguide": 5
  },
  "genai_api_calls": 1,
  "processing_time_seconds": 2.34,
  "estimated_cost_usd": 0.0002
}
```

## Semantic Style-Guide Retrieval

The application uses semantic search to retrieve only relevant style-guide rules for each paragraph batch:

1. Style guide is parsed into individual rules
2. Embeddings are generated and cached (sentence-transformers)
3. For each batch, the system retrieves the top 10 semantically similar rules
4. Only relevant rules are sent to the LLM

This reduces prompt size compared to sending the entire style guide.

**To use full style guide instead:**
```bash
python main.py -i doc.xml -l en -s guide.docx --no-rag
```

## Locale Support

The `--lang` parameter (BCP-47 format) instructs the LLM to follow locale-specific conventions:

```bash
python main.py -i doc.xml -l en-GB -s guide.docx  # British English
python main.py -i doc.xml -l fr -s guide.docx     # French
```

The LLM applies appropriate date formats, number formats, quotation marks, and spelling conventions based on the locale.

## Key Implementation Decisions

### 1. Semantic Style-Guide Retrieval

Style guides often contain 100+ rules, but only a few are relevant to any given paragraph. The application uses embeddings (sentence-transformers) and FAISS to retrieve the top 10 semantically similar rules for each batch. This reduces prompt size while maintaining style-guide alignment.

### 2. Pure-Text Paragraphs Only

XML mixed content (e.g., `<p>Text with <b>bold</b> words</p>`) is complex to edit correctly because text is distributed across `.text` and `.tail` attributes. To avoid corruption risks, only pure-text `<p>` elements are processed. Mixed-content paragraphs are skipped and preserved unchanged.

### 3. Text Invariance Validation

The original text must be preserved exactly (only `<error>` tags are added). The application:
- Makes a deep copy of the XML tree before processing
- Validates the output by comparing extracted text character-by-character
- Refuses to save if validation fails

### 4. Batch Processing

Processing paragraphs in batches (default: 5) reduces the number of API calls. Each paragraph is assigned an index so errors can be mapped back correctly.

## Project Structure

```
xml_proofreader/
├── main.py                          # CLI + orchestration
├── xml_processor.py                 # XML parsing, error injection
├── proofreader.py                   # OpenAI integration, batching
├── styleguide.py                    # .docx parsing
├── validator.py                     # Text invariance verification
├── utils.py                         # Logging, metrics
├── tests/                           # Unit & integration tests
│   ├── test_xml_processor.py
│   ├── test_validator.py
│   ├── test_integration.py
│   └── README.md
|   |__ test_xml_processor.py
├── requirements.txt                 # Dependencies
├── .env.example                     # Environment template
├── .gitignore
└── README.md                        # This file
|__ QUICKSTART.md
```

## How It Works

### Processing Pipeline

1. **Parse XML** - Load and validate XML structure
2. **Extract Paragraphs** - Find all `<p>` elements via XPath
3. **Filter Pure-Text** - Process only paragraphs without nested tags
4. **Create Batches** - Group paragraphs (default: 5 per batch)
5. **Retrieve Relevant Rules** - Use semantic search to get top 10 style-guide rules for batch
6. **Call OpenAI** - Send batch with retrieved rules
7. **Parse Responses** - Extract error objects with corrections
8. **Inject Error Tags** - Build new paragraph structure with `<error>` elements
9. **Validate Invariant** - Verify text matches original exactly
10. **Write Output** - Save corrected XML with `pretty_print=False`
11. **Generate Metrics** - Save processing statistics to JSON

## Testing

### Run Tests

```bash
# Run all tests
pytest tests/

# Run with verbose output
pytest tests/ -v

# Run specific test file
pytest tests/test_xml_processor.py

# Run with coverage
pytest tests/ --cov=. --cov-report=html
```

### Test Coverage

- **Unit Tests**: XML processing, validation, text extraction
- **Integration Tests**: End-to-end processing of example files
- **Edge Cases**: Unicode, repeated words, empty paragraphs

### Key Test Scenarios

1. Pure-text vs mixed-content filtering
2. Text extraction with `itertext()`
3. Single and multiple error injection
4. Validation catches text changes
5. Position finding and text matching

## Performance

Typical processing times with `batch_size=5`:
- **100 paragraphs**: ~15 seconds
- **Estimated cost**: ~$0.0002 per 5-paragraph batch (gpt-4o-mini)

## Future Improvements

- **Mixed-Content Support**: Implement proper tail handling for nested tags
- **Parallel Batching**: Process multiple batches concurrently


## Dependencies

| Library | Version | Purpose |
|---------|---------|---------|
| lxml | ≥5.0.0 | XML parsing with namespace preservation |
| python-docx | ≥1.0.0 | Style guide .docx parsing |
| openai | ≥1.0.0 | OpenAI API client || sentence-transformers | ≥2.2.0 | Local embeddings for RAG retrieval |
| faiss-cpu | ≥1.7.0 | Vector search for semantic retrieval |
| numpy | ≥1.24.0 | Array operations for embeddings || click | ≥8.0.0 | CLI framework |
| python-dotenv | ≥1.0.0 | Environment variable management |
| pytest | ≥8.0.0 | Testing framework |


## Troubleshooting

### "OPENAI_API_KEY not found"
- Ensure `.env` file exists with `OPENAI_API_KEY=your-key`
- Or set environment variable: `export OPENAI_API_KEY=your-key`

### "VALIDATION FAILED"
- This means text was corrupted during processing (safety mechanism)
- File is NOT saved to prevent corruption
- Check logs for details on which paragraph failed
- This should not happen in normal operation - report as bug

### "No processable paragraphs found"
- All paragraphs have nested tags (mixed content)
- Solution: Ensure document has some pure-text paragraphs
- Or this is expected behavior for mixed-content documents

### "API Rate Limit"
- Reduce `--batch-size` to make fewer calls
- Add delay between batches (modify `proofreader.py`)
- Check OpenAI account rate limits


---

**Built with focus on correctness, safety, and pragmatic engineering decisions.**
