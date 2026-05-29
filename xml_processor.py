"""
XML processing module with lxml.

Handles XML parsing, paragraph extraction, and error tag injection.
CRITICAL: Processes pure-text paragraphs only to avoid mixed-content complexity.
"""

from lxml import etree
from pathlib import Path
from typing import List, Tuple, Optional
import logging

logger = logging.getLogger("xml_proofreader")


def parse_xml(file_path: Path) -> etree._ElementTree:
    """
    Parse XML file with careful preservation of formatting.
    
    Args:
        file_path: Path to XML file
        
    Returns:
        Parsed ElementTree
        
    Raises:
        Exception: If XML parsing fails
    """
    parser = etree.XMLParser(
        remove_blank_text=False,  # Preserve whitespace
        strip_cdata=False          # Preserve CDATA sections
    )
    
    try:
        tree = etree.parse(str(file_path), parser)
        logger.info(f"Successfully parsed XML: {file_path.name}")
        return tree
    except Exception as e:
        logger.error(f"Failed to parse XML: {e}")
        raise


def extract_p_elements(tree: etree._ElementTree) -> List[etree._Element]:
    """
    Extract all <p> elements from XML tree.
    
    Args:
        tree: Parsed XML tree
        
    Returns:
        List of <p> elements
    """
    return tree.getroot().xpath('.//p')


def extract_text_from_p(p_element: etree._Element) -> str:
    """
    Extract complete text from paragraph element.
    
    CRITICAL: Use itertext() to get ALL text, including text
    after child elements (tails).
    
    Args:
        p_element: Paragraph element
        
    Returns:
        Complete text content
    """
    return "".join(p_element.itertext())


def is_pure_text_paragraph(p_element: etree._Element) -> bool:
    """
    Check if paragraph has no child elements (pure text only).
    
    This is a key simplification: we only process pure-text paragraphs
    to avoid the complexity of mixed-content XML editing.
    
    Args:
        p_element: Paragraph element
        
    Returns:
        True if paragraph contains only text (no child tags)
    """
    return len(p_element) == 0


def get_processable_paragraphs(p_elements: List[etree._Element]) -> Tuple[List[etree._Element], int]:
    """
    Filter to pure-text paragraphs only.
    
    Args:
        p_elements: List of all paragraph elements
        
    Returns:
        Tuple of (processable paragraphs, skipped count)
    """
    processable = []
    skipped = 0
    
    for p in p_elements:
        if is_pure_text_paragraph(p):
            processable.append(p)
        else:
            skipped += 1
            if hasattr(p, 'sourceline'):
                logger.info(f"Skipping mixed-content paragraph (line {p.sourceline})")
            else:
                logger.info("Skipping mixed-content paragraph")
    
    logger.info(f"Processing {len(processable)} pure-text paragraphs, skipped {skipped} mixed-content")
    return processable, skipped


def find_text_position(paragraph_text: str, incorrect_text: str) -> Optional[Tuple[int, int]]:
    """
    Find position of incorrect text in paragraph.
    
    Args:
        paragraph_text: Full paragraph text
        incorrect_text: Text to find
        
    Returns:
        Tuple of (start, end) positions, or None if not found
    """
    start = paragraph_text.find(incorrect_text)
    
    if start == -1:
        logger.warning(f"Could not find '{incorrect_text}' in paragraph")
        return None
    
    end = start + len(incorrect_text)
    return (start, end)


def inject_multiple_errors(p_element: etree._Element, 
                          errors_list: List[dict], 
                          paragraph_text: str) -> None:
    """
    Inject multiple errors into a pure-text paragraph.
    
    Process from right to left to maintain position accuracy.
    
    Args:
        p_element: Paragraph element to modify
        errors_list: List of error dicts with 'incorrect_text', 'correction', 'type', 'reason'
        paragraph_text: Original paragraph text (before modifications)
    """
    # Find positions for all errors
    errors_with_pos = []
    for error in errors_list:
        position = find_text_position(paragraph_text, error['incorrect_text'])
        if position:
            errors_with_pos.append({
                'start': position[0],
                'end': position[1],
                'data': error
            })
        else:
            logger.warning(f"Skipping error - text not found: {error['incorrect_text']}")
    
    if not errors_with_pos:
        return
    
    # Sort by start position (ascending) for segment building
    errors_with_pos.sort(key=lambda x: x['start'])
    
    # Build segments: text and error elements
    segments = []
    last_end = 0
    
    for err in errors_with_pos:
        # Add text before this error
        if err['start'] > last_end:
            segments.append({
                'type': 'text',
                'content': paragraph_text[last_end:err['start']]
            })
        
        # Add error element
        segments.append({
            'type': 'error',
            'content': paragraph_text[err['start']:err['end']],  # Original incorrect text
            'correction': err['data']['correction'],
            'error_type': err['data']['type'],
            'reason': err['data'].get('reason', '')
        })
        
        last_end = err['end']
    
    # Add remaining text after last error
    if last_end < len(paragraph_text):
        segments.append({
            'type': 'text',
            'content': paragraph_text[last_end:]
        })
    
    # Clear paragraph and rebuild with segments
    # CRITICAL: Save tail (whitespace after </p>) before clearing
    saved_tail = p_element.tail
    p_element.text = ""
    p_element.clear()
    p_element.tail = saved_tail  # Restore whitespace
    
    for i, segment in enumerate(segments):
        if segment['type'] == 'text':
            if i == 0:
                # First segment becomes element text
                p_element.text = segment['content']
            else:
                # Subsequent text becomes tail of previous element
                if len(p_element) > 0:
                    p_element[-1].tail = segment['content']
        else:
            # Create error element
            error_elem = etree.Element("error")
            error_elem.set("type", segment['error_type'])
            error_elem.set("correction", segment['correction'])
            if segment['reason']:
                error_elem.set("reason", segment['reason'])
            error_elem.text = segment['content']
            error_elem.tail = ""
            p_element.append(error_elem)


def write_xml(tree: etree._ElementTree, output_path: Path) -> None:
    """
    Write XML preserving formatting.
    
    CRITICAL: pretty_print=False to preserve original formatting!
    
    Args:
        tree: XML tree to write
        output_path: Output file path
    """
    tree.write(
        str(output_path),
        encoding='UTF-8',
        xml_declaration=True,
        pretty_print=False  # CRITICAL: Don't modify formatting!
    )
    logger.info(f"Wrote XML to: {output_path}")
