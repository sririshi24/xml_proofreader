#!/usr/bin/env python3
"""
Simple test script for RAG-based style guide retriever.
Pass a paragraph and see what rules are retrieved.
"""

import sys
from pathlib import Path
from styleguide_retriever import StyleGuideRetriever, demo_retrieval


def test_with_examples():
    """Test with various example paragraphs."""
    
    test_cases = [
        {
            "paragraph": "john smith went to london on monday",
            "description": "Capitalization issues"
        },
        {
            "paragraph": "The list includes apples oranges and bananas",
            "description": "Missing commas in list"
        },
        {
            "paragraph": "The data was analyzed by the team",
            "description": "Grammar - passive voice"
        },
        {
            "paragraph": "She went to the stor yesterday",
            "description": "Spelling error"
        },
        {
            "paragraph": "The company CEO announced 12 new initiatives",
            "description": "Numbers and capitalization"
        }
    ]
    
    for i, test_case in enumerate(test_cases, 1):
        print(f"\n\n{'#' * 80}")
        print(f"TEST CASE {i}: {test_case['description']}")
        print(f"{'#' * 80}")
        
        demo_retrieval(test_case['paragraph'])
        
        if i < len(test_cases):
            input("\nPress Enter for next test case...")


def interactive_mode():
    """Interactive mode - enter paragraphs to test."""
    print("\n" + "=" * 80)
    print("INTERACTIVE RAG RETRIEVAL TEST")
    print("=" * 80)
    print("\nEnter paragraphs to see what style guide rules are retrieved.")
    print("Type 'quit' or 'exit' to stop.\n")
    
    retriever = StyleGuideRetriever()
    
    while True:
        try:
            paragraph = input("\nEnter paragraph: ").strip()
            
            if paragraph.lower() in ['quit', 'exit', 'q']:
                print("Goodbye!")
                break
            
            if not paragraph:
                print("Please enter some text.")
                continue
            
            demo_retrieval(paragraph)
            
        except KeyboardInterrupt:
            print("\n\nGoodbye!")
            break
        except Exception as e:
            print(f"Error: {e}")


def main():
    """Main entry point."""
    styleguide_path = None
    
    # Check for --styleguide option
    if '--styleguide' in sys.argv:
        idx = sys.argv.index('--styleguide')
        if idx + 1 < len(sys.argv):
            styleguide_path = Path(sys.argv[idx + 1])
            # Remove --styleguide and its value from argv
            sys.argv.pop(idx)
            sys.argv.pop(idx)
    
    if len(sys.argv) > 1:
        if sys.argv[1] == '--interactive':
            interactive_mode()
        elif sys.argv[1] == '--examples':
            test_with_examples()
        else:
            # Direct paragraph input
            paragraph = " ".join(sys.argv[1:])
            demo_retrieval(paragraph, styleguide_path)
    else:
        # Default: run examples
        print("Usage:")
        print("  python test_retriever.py <paragraph>                           # Test specific paragraph")
        print("  python test_retriever.py --styleguide file.docx <paragraph>    # Test with DOCX file")
        print("  python test_retriever.py --examples                            # Run example test cases")
        print("  python test_retriever.py --interactive                         # Interactive mode")
        print("\nRunning example test cases...\n")
        test_with_examples()


if __name__ == "__main__":
    main()
