"""
RAG-based Style Guide Retriever using Semantic Search
Pure embedding-based approach with local models and FAISS.
"""

import pickle
import hashlib
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass
import logging
import numpy as np

try:
    from docx import Document
except ImportError:
    Document = None

try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False

try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False

logger = logging.getLogger("xml_proofreader")


@dataclass
class Rule:
    """A single style guide rule."""
    id: int
    text: str
    section: str
    score: float = 0.0


class StyleGuideRetriever:
    """Semantic RAG retriever using sentence-transformers + FAISS."""
    
    def __init__(self, 
                 docx_path: Optional[Path] = None,
                 model_name: str = 'all-MiniLM-L6-v2',
                 cache_dir: str = 'cache'):
        """
        Initialize semantic retriever.
        
        Args:
            docx_path: Path to style guide DOCX file
            model_name: Sentence transformer model name
            cache_dir: Directory for caching embeddings
        """
        if not SENTENCE_TRANSFORMERS_AVAILABLE:
            raise ImportError(
                "sentence-transformers not installed. "
                "Run: pip install sentence-transformers"
            )
        
        if not FAISS_AVAILABLE:
            raise ImportError(
                "faiss not installed. "
                "Run: pip install faiss-cpu"
            )
        
        self.model_name = model_name
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        
        # Load embedding model
        logger.info(f"Loading embedding model: {model_name}")
        self.model = SentenceTransformer(model_name)
        self.dimension = self.model.get_sentence_embedding_dimension()
        logger.info(f"Model loaded. Embedding dimension: {self.dimension}")
        
        # Parse rules
        self.rules = self._parse_docx(docx_path) if docx_path else self._get_default_rules()
        logger.info(f"Loaded {len(self.rules)} rules")
        
        # Build or load index
        cache_key = self._get_cache_key(docx_path)
        cache_path = self.cache_dir / f"{cache_key}.pkl"
        faiss_path = self.cache_dir / f"{cache_key}.faiss"
        
        if cache_path.exists() and faiss_path.exists():
            self._load_from_cache(cache_path, faiss_path)
        else:
            self._build_index()
            self._save_to_cache(cache_path, faiss_path)
        
        logger.info("Retriever initialized and ready")
    
    def _get_cache_key(self, docx_path: Optional[Path]) -> str:
        """Generate cache key based on file path and content."""
        if not docx_path or not docx_path.exists():
            return "default_rules"
        
        # Use file path and modification time for cache key
        mtime = docx_path.stat().st_mtime
        key_string = f"{docx_path.absolute()}_{mtime}_{self.model_name}"
        return hashlib.md5(key_string.encode()).hexdigest()
    
    def _parse_docx(self, docx_path: Path) -> List[Rule]:
        """Parse DOCX file into rule chunks."""
        if Document is None:
            logger.warning("python-docx not installed, using defaults")
            return self._get_default_rules()
        
        if not docx_path.exists():
            logger.warning(f"Style guide not found: {docx_path}")
            return self._get_default_rules()
        
        try:
            doc = Document(docx_path)
            rules = []
            current_section = "General"
            rule_id = 0
            
            for para in doc.paragraphs:
                text = para.text.strip()
                if not text:
                    continue
                
                # Detect headers
                is_header = False
                if para.runs and len(para.runs) > 0 and para.runs[0].bold:
                    is_header = True
                elif len(text) < 50 and text.endswith(':'):
                    is_header = True
                
                if is_header:
                    current_section = text.rstrip(':')
                    logger.debug(f"Section: {current_section}")
                else:
                    rule_id += 1
                    rules.append(Rule(
                        id=rule_id,
                        text=text,
                        section=current_section
                    ))
            
            logger.info(f"Parsed {len(rules)} rules from {docx_path.name}")
            return rules
            
        except Exception as e:
            logger.error(f"Error parsing DOCX: {e}")
            return self._get_default_rules()
    
    def _get_default_rules(self) -> List[Rule]:
        """Return default rules if no DOCX provided."""
        default_rules = [
            ("Capitalization", "Capitalize proper nouns including names of people, places, days, and months"),
            ("Capitalization", "Capitalize the first word of every sentence"),
            ("Capitalization", "Do not capitalize common nouns unless they start a sentence"),
            ("Punctuation", "Use commas to separate items in a list of three or more items"),
            ("Punctuation", "End every sentence with appropriate punctuation"),
            ("Punctuation", "Use hyphens for compound adjectives before nouns"),
            ("Grammar", "Ensure subject-verb agreement in all sentences"),
            ("Grammar", "Use active voice whenever possible for clarity"),
            ("Grammar", "Avoid sentence fragments"),
            ("Spelling", "Use correct spelling according to standard dictionary"),
            ("Spelling", "Spell out numbers one through nine"),
        ]
        
        return [
            Rule(id=i, text=text, section=section)
            for i, (section, text) in enumerate(default_rules, 1)
        ]
    
    def _build_index(self):
        """Build FAISS index from rules."""
        logger.info("Generating embeddings for all rules...")
        
        # Extract rule texts
        rule_texts = [rule.text for rule in self.rules]
        
        # Generate embeddings
        embeddings = self.model.encode(
            rule_texts,
            convert_to_numpy=True,
            show_progress_bar=True,
            batch_size=32
        )
        
        # Normalize for cosine similarity
        faiss.normalize_L2(embeddings)
        
        # Build FAISS index (exact search)
        self.index = faiss.IndexFlatIP(self.dimension)
        self.index.add(embeddings.astype('float32'))
        
        logger.info(f"Built FAISS index with {self.index.ntotal} vectors")
    
    def _save_to_cache(self, cache_path: Path, faiss_path: Path):
        """Save embeddings and index to cache."""
        try:
            # Save rules metadata
            with open(cache_path, 'wb') as f:
                pickle.dump(self.rules, f)
            
            # Save FAISS index
            faiss.write_index(self.index, str(faiss_path))
            
            logger.info(f"Cached embeddings to {cache_path}")
        except Exception as e:
            logger.warning(f"Failed to save cache: {e}")
    
    def _load_from_cache(self, cache_path: Path, faiss_path: Path):
        """Load embeddings and index from cache."""
        try:
            # Load rules metadata
            with open(cache_path, 'rb') as f:
                cached_rules = pickle.load(f)
            
            # Load FAISS index
            self.index = faiss.read_index(str(faiss_path))
            
            # Verify consistency
            if len(cached_rules) == self.index.ntotal:
                logger.info(f"Loaded from cache: {len(cached_rules)} rules")
            else:
                logger.warning("Cache inconsistent, rebuilding...")
                self._build_index()
        except Exception as e:
            logger.warning(f"Failed to load cache: {e}, rebuilding...")
            self._build_index()
    
    def retrieve(self, paragraph: str, top_k: int = 5) -> List[Rule]:
        """
        Retrieve relevant rules using semantic similarity.
        
        Args:
            paragraph: The text to analyze
            top_k: Number of rules to return
            
        Returns:
            List of relevant Rule objects with similarity scores
        """
        if not paragraph.strip():
            logger.warning("Empty paragraph provided")
            return self.rules[:top_k]
        
        # Embed the query paragraph
        query_embedding = self.model.encode(
            [paragraph],
            convert_to_numpy=True,
            show_progress_bar=False
        )
        
        # Normalize for cosine similarity
        faiss.normalize_L2(query_embedding)
        
        # Search FAISS index
        similarities, indices = self.index.search(
            query_embedding.astype('float32'), 
            min(top_k, len(self.rules))
        )
        
        # Build result list
        results = []
        for i, (idx, score) in enumerate(zip(indices[0], similarities[0])):
            rule = Rule(
                id=self.rules[idx].id,
                text=self.rules[idx].text,
                section=self.rules[idx].section,
                score=float(score)
            )
            results.append(rule)
        
        logger.debug(f"Retrieved {len(results)} rules for paragraph (top score: {results[0].score:.3f})")
        return results
    
    def format_for_prompt(self, rules: List[Rule]) -> str:
        """Format rules for LLM prompt."""
        if not rules:
            return "Standard English grammar and spelling rules."
        
        lines = []
        for i, rule in enumerate(rules, 1):
            lines.append(f"{i}. {rule.text}")
        
        return "\n".join(lines)
    
    def get_all_rules(self) -> List[Rule]:
        """Get all loaded rules."""
        return self.rules
    
    def get_stats(self) -> Dict:
        """Get statistics about loaded rules."""
        section_counts = {}
        for rule in self.rules:
            section_counts[rule.section] = section_counts.get(rule.section, 0) + 1
        
        return {
            "total_rules": len(self.rules),
            "sections": section_counts,
            "model": self.model_name,
            "dimension": self.dimension,
            "index_size": self.index.ntotal if hasattr(self, 'index') else 0
        }


def demo_retrieval(paragraph: str, styleguide_path: Optional[Path] = None):
    """
    Demo function: Show what rules are retrieved for a paragraph.
    
    Args:
        paragraph: The text to analyze
        styleguide_path: Optional path to DOCX style guide
    """
    print("=" * 80)
    print("SEMANTIC RAG RETRIEVAL DEMO (Embeddings + FAISS)")
    print("=" * 80)
    
    # Initialize retriever
    print("\nInitializing retriever...")
    retriever = StyleGuideRetriever(styleguide_path)
    
    stats = retriever.get_stats()
    print(f"\n✓ Loaded {stats['total_rules']} rules")
    print(f"✓ Model: {stats['model']} ({stats['dimension']} dimensions)")
    print(f"✓ FAISS index: {stats['index_size']} vectors")
    
    # Show paragraph
    print(f"\n{'─' * 80}")
    print("INPUT PARAGRAPH:")
    print(f"{'─' * 80}")
    print(f'"{paragraph}"')
    
    # Retrieve rules
    print("\nRetrieving relevant rules...")
    retrieved = retriever.retrieve(paragraph, top_k=5)
    
    # Display results
    print(f"\n{'─' * 80}")
    print(f"RETRIEVED {len(retrieved)} RELEVANT RULES (by semantic similarity):")
    print(f"{'─' * 80}")
    
    if not retrieved:
        print("No rules retrieved")
    else:
        for i, rule in enumerate(retrieved, 1):
            print(f"\n{i}. [Section: {rule.section}] [Similarity: {rule.score:.3f}]")
            print(f"   Rule: {rule.text}")
    
    # Show formatted output for LLM
    print(f"\n{'─' * 80}")
    print("FORMATTED FOR LLM PROMPT:")
    print(f"{'─' * 80}")
    formatted = retriever.format_for_prompt(retrieved)
    print(formatted)
    
    # Token comparison
    all_rules_text = "\n".join([r.text for r in retriever.rules])
    print(f"\n{'─' * 80}")
    print("TOKEN SAVINGS:")
    print(f"{'─' * 80}")
    print(f"Full guide: ~{len(all_rules_text) // 4} tokens")
    print(f"Retrieved:  ~{len(formatted) // 4} tokens")
    savings = (1 - len(formatted)/len(all_rules_text)) * 100 if len(all_rules_text) > 0 else 0
    print(f"Savings:    ~{savings:.0f}%")
    
    print("\n" + "=" * 80)


if __name__ == "__main__":
    # Quick test
    import sys
    
    if len(sys.argv) > 1:
        test_paragraph = " ".join(sys.argv[1:])
    else:
        test_paragraph = "john smith went to london on monday to meet the CEO"
    
    demo_retrieval(test_paragraph)
