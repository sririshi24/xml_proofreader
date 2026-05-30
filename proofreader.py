"""
Proofreader module using OpenAI API.

Handles batch processing, OpenAI calls, and error detection.
"""

import json
import os
import time
from typing import List, Dict, Any, Optional
import logging

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

logger = logging.getLogger("xml_proofreader")


def create_batches(paragraphs: List[tuple], batch_size: int = 5) -> List[List[tuple]]:
    """
    Create batches of paragraphs for processing.
    
    Args:
        paragraphs: List of (index, element, text) tuples
        batch_size: Number of paragraphs per batch
        
    Returns:
        List of batches
    """
    batches = []
    for i in range(0, len(paragraphs), batch_size):
        batches.append(paragraphs[i:i+batch_size])
    return batches


def build_prompt(language: str, 
                style_guide_summary: str, 
                paragraphs: List[tuple]) -> str:
    """
    Build prompt for OpenAI API.
    
    Args:
        language: Language code (e.g., 'en', 'fr')
        style_guide_summary: Style guide text
        paragraphs: List of (index, element, text) tuples
        
    Returns:
        Formatted prompt string
    """
    # Format paragraphs as JSON
    paragraphs_data = [
        {"index": idx, "text": text}
        for idx, _, text in paragraphs
    ]
    paragraphs_json = json.dumps(paragraphs_data, indent=2, ensure_ascii=False)
    
    prompt = f"""You are a professional proofreader. Analyze texts and identify errors.

Language: {language}
Apply all standard conventions for the "{language}" locale (BCP-47).

Style Guide Summary:
{style_guide_summary}

Texts:
{paragraphs_json}

REQUIRED OUTPUT FORMAT - Return a JSON object with an "errors" key containing an array:

{{
  "errors": [
    {{
      "paragraph_index": 0,
      "errors": [
        {{
          "incorrect_text": "<smallest uniquely identifiable incorrect phrase>",
          "correction": "<corrected text>",
          "type": "spelling|grammar|punctuation|capitalization|clarity|styleguide",
          "reason": "<brief explanation>"
        }}
      ]
    }},
    {{
      "paragraph_index": 1,
      "errors": []
    }}
  ]
}}

CRITICAL RULES:
1. Return a JSON object with "errors" key containing an array
2. One object per paragraph with paragraph_index matching the input index
3. Use incorrect_text (NOT character positions)
4. Return the SMALLEST UNIQUELY IDENTIFIABLE incorrect phrase
5. If a word appears multiple times, include enough context to disambiguate
6. Do NOT suggest overlapping corrections
7. Do NOT rewrite entire sentences - only identify minimal incorrect spans
8. Return empty errors array [] if no errors found in that paragraph
9. Return ONLY valid JSON (no markdown code blocks)

Examples:
- Good: "incorrect_text": "the dog" (if "the" appears multiple times)
- Bad: "incorrect_text": "the" (ambiguous)
- Good: "incorrect_text": "committe" (unique misspelling)
- Bad: Correcting both "john" and "john smith" (overlapping)

IMPORTANT: Your response must be {{"errors": [...]}} format."""

    
    return prompt


def call_openai_with_retry(client: Any,
                          prompt: str,
                          model: str = "gpt-4o-mini",
                          max_retries: int = 3) -> str:
    """
    Call OpenAI API with retry logic.
    
    Args:
        client: OpenAI client instance
        prompt: Prompt text
        model: Model name
        max_retries: Maximum retry attempts
        
    Returns:
        API response text
        
    Raises:
        Exception: If all retries fail
    """
    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": "You are a professional proofreader. Return only valid JSON array format."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0,
                response_format={"type": "json_object"}
            )
            
            response_text = response.choices[0].message.content
            
            # Log response in debug mode
            logger.debug(f"Raw API response (first 500 chars): {response_text[:500]}")
            
            return response_text
            
        except Exception as e:
            logger.warning(f"API call attempt {attempt + 1} failed: {e}")
            if attempt == max_retries - 1:
                raise
            time.sleep(2 ** attempt)  # Exponential backoff


def parse_api_response(response_text: str, save_debug: bool = False) -> List[Dict]:
    """
    Parse API response JSON.
    
    Handles various response formats and extracts error data.
    
    Args:
        response_text: Response text from API
        save_debug: If True, save response to file in debug mode
        
    Returns:
        List of paragraph error dictionaries
    """
    try:
        # Remove markdown code blocks if present
        cleaned = response_text.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        if cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()
        
        data = json.loads(cleaned)
        
        # Debug: Save response to file if requested
        if save_debug and logger.level <= logging.DEBUG:
            debug_dir = "debug"
            os.makedirs(debug_dir, exist_ok=True)
            debug_file = os.path.join(debug_dir, f"llm_response_{int(time.time())}.json")
            with open(debug_file, 'w') as f:
                json.dump(data, f, indent=2)
            logger.debug(f"Saved LLM response to: {debug_file}")
        
        # Log the structure in debug mode
        logger.debug(f"Response type: {type(data)}")
        if isinstance(data, dict):
            logger.debug(f"Response keys: {list(data.keys())}")
        
        # Handle different response formats
        if isinstance(data, list):
            logger.debug(f"Response is a list with {len(data)} items")
            return data
        elif isinstance(data, dict):
            # Check if it's a single paragraph response
            if "paragraph_index" in data:
                logger.debug("Response is a single paragraph dict")
                return [data]
            # Check if it has a 'results', 'paragraphs', or 'errors' key
            elif "results" in data:
                logger.debug("Response has 'results' key")
                return data["results"]
            elif "paragraphs" in data:
                logger.debug("Response has 'paragraphs' key")
                return data["paragraphs"]
            elif "errors" in data:
                logger.debug("Response has 'errors' key (expected format)")
                return data["errors"]
        
        logger.warning("Unexpected response format, returning empty list")
        logger.warning(f"Response data structure: {json.dumps(data, indent=2)[:500]}")
        return []
        
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse JSON response: {e}")
        logger.error(f"Response text: {response_text[:500]}")
        return []


class Proofreader:
    """
    Proofreader using OpenAI API with optional RAG-based style guide retrieval.
    """
    
    def __init__(self, api_key: str, model: str = "gpt-4o-mini", retriever=None):
        """
        Initialize proofreader.
        
        Args:
            api_key: OpenAI API key
            model: Model name to use
            retriever: Optional StyleGuideRetriever instance for RAG-based retrieval
        """
        if OpenAI is None:
            raise ImportError(
                "openai package not installed. "
                "Install it with: pip install openai"
            )
        
        self.client = OpenAI(api_key=api_key)
        self.model = model
        self.retriever = retriever
        
        if retriever:
            logger.info(f"Initialized proofreader with model: {model} (RAG retrieval enabled)")
        else:
            logger.info(f"Initialized proofreader with model: {model}")
    
    def _get_relevant_rules_for_batch(self, batch: List[tuple]) -> str:
        """
        Retrieve relevant style guide rules for a batch of paragraphs.
        
        Uses batch-level retrieval strategy: concatenates all paragraph texts
        and retrieves rules once for the entire batch.
        
        Args:
            batch: List of (index, element, text) tuples
            
        Returns:
            Formatted style guide text for LLM prompt
        """
        if not self.retriever:
            return "Standard English grammar and spelling rules."
        
        # Concatenate all paragraph texts from the batch
        combined_text = " ".join([text for _, _, text in batch])
        
        # Retrieve relevant rules (top 10 for batch)
        logger.debug(f"Retrieving rules for batch of {len(batch)} paragraphs")
        rules = self.retriever.retrieve(combined_text, top_k=10)
        
        if rules:
            logger.debug(f"Retrieved {len(rules)} rules (top similarity: {rules[0].score:.3f})")
        
        # Format for prompt
        formatted_rules = self.retriever.format_for_prompt(rules)
        
        return formatted_rules
    
    def proofread_batch(self, 
                       paragraphs: List[tuple],
                       language: str,
                       style_guide_summary: Optional[str] = None) -> List[Dict]:
        """
        Proofread a batch of paragraphs.
        
        Args:
            paragraphs: List of (index, element, text) tuples
            language: Language code
            style_guide_summary: Style guide text (optional if retriever is set)
            
        Returns:
            List of error dictionaries per paragraph
        """
        # Get style guide text - either from retriever or provided summary
        if self.retriever:
            style_guide_text = self._get_relevant_rules_for_batch(paragraphs)
            logger.debug("Using RAG-retrieved rules for this batch")
        elif style_guide_summary:
            style_guide_text = style_guide_summary
            logger.debug("Using provided style guide summary")
        else:
            style_guide_text = "Standard English grammar and spelling rules."
            logger.warning("No style guide provided, using defaults")
        
        prompt = build_prompt(language, style_guide_text, paragraphs)
        
        logger.debug(f"Sending batch of {len(paragraphs)} paragraphs to API")
        
        response_text = call_openai_with_retry(self.client, prompt, self.model)
        
        results = parse_api_response(response_text, save_debug=True)
        
        logger.debug(f"Received {len(results)} results from API")
        
        return results
    
    def proofread_all(self,
                     paragraphs: List[tuple],
                     language: str,
                     style_guide_summary: Optional[str] = None,
                     batch_size: int = 5) -> Dict[int, List[Dict]]:
        """
        Proofread all paragraphs in batches.
        
        Args:
            paragraphs: List of (index, element, text) tuples
            language: Language code
            style_guide_summary: Style guide text (optional if retriever is set)
            batch_size: Batch size
            
        Returns:
            Dictionary mapping paragraph index to list of errors
        """
        batches = create_batches(paragraphs, batch_size)
        all_errors = {}
        
        logger.info(f"Processing {len(paragraphs)} paragraphs in {len(batches)} batches")
        
        for i, batch in enumerate(batches, 1):
            logger.info(f"Processing batch {i}/{len(batches)}")
            
            try:
                results = self.proofread_batch(batch, language, style_guide_summary)
                
                # Map results back to paragraph indices
                for result in results:
                    para_idx = result.get("paragraph_index")
                    errors = result.get("errors", [])
                    
                    if para_idx is not None:
                        all_errors[para_idx] = errors
                        if errors:
                            logger.info(f"  Paragraph {para_idx}: {len(errors)} errors found")
                
            except Exception as e:
                logger.error(f"Error processing batch {i}: {e}")
                # Continue with next batch
                continue
        
        return all_errors
