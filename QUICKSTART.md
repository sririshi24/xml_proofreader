# Quick Start Guide

Get up and running with XML Proofreader in 5 minutes.

## Step 1: Install Dependencies

```bash
cd xml_proofreader
pip install -r requirements.txt
```

## Step 2: Configure API Key

```bash
# Copy the example environment file
cp .env.example .env

# Edit .env and add your OpenAI API key
nano .env  # or use your preferred editor
```

Add your API key:
```
OPENAI_API_KEY=sk-your-actual-key-here
```

## Step 3: Test with Example File

```bash
# Process the example input file
python main.py \
  --input instructions/example_input.xml \
  --lang en \
  --verbose
```

Expected output:
- `instructions/example_input.corrected.xml` - XML with error tags
- `instructions/example_input.corrected_metrics.json` - Processing metrics
- Console summary of errors found

## Step 4: Run Tests (Optional)

```bash
# Run all tests
pytest tests/ -v

# Run specific test
pytest tests/test_xml_processor.py -v
```

## Step 5: Process Your Own Files

```bash
# Basic usage
python main.py --input your_document.xml --lang en

# With style guide
python main.py \
  --input your_document.xml \
  --lang en \
  --styleguide your_styleguide.docx \
  --batch-size 10
```

## Troubleshooting

### Import Errors
If you see `ModuleNotFoundError`, install dependencies:
```bash
pip install -r requirements.txt
```

### API Key Not Found
Ensure `.env` file exists and contains `OPENAI_API_KEY=your-key`

### No Paragraphs Processed
Your XML may only have mixed-content paragraphs. Check logs for skipped paragraphs.

## Next Steps

- Read [README.md](README.md) for full documentation
- Check [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) for design details
- Explore test files in `tests/` for usage examples

## Quick Command Reference

```bash
# Show help
python main.py --help

# Basic processing
python main.py -i file.xml -l en

# With style guide and custom output
python main.py -i file.xml -l en -s guide.docx -o output.xml

# Verbose mode
python main.py -i file.xml -l en -v

# Larger batches for speed
python main.py -i file.xml -l en -b 10
```

## What to Expect

1. **Input**: XML file with `<p>` elements
2. **Processing**: 
   - Extracts pure-text paragraphs
   - Sends to OpenAI in batches
   - Receives error corrections
3. **Output**: 
   - `.corrected.xml` with `<error>` tags
   - `_metrics.json` with statistics
4. **Validation**: Ensures original text is preserved

## Example Output

Input paragraph:
```xml
<p>The committe has decided to postpone the meeting.</p>
```

Output paragraph:
```xml
<p>The <error type="spelling" correction="committee">committe</error> has decided to postpone the meeting.</p>
```

---

For detailed documentation, see [README.md](README.md)
