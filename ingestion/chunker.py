import re

VALID_SOURCE_TYPES = {
    "doctor_authored",
    "lab_report",
    "patient_uploaded_unverified"
}

def chunk_document(doc_id: str, pages: list[dict], source_type: str) -> list[dict]:
    """
    Splits extracted page text into sentence/paragraph chunks with exact offsets.
    Schema: {chunk_id, doc_id, page, start, end, text, source_type}
    """
    if source_type not in VALID_SOURCE_TYPES:
        raise ValueError(f"Invalid source_type '{source_type}'. Must be one of {VALID_SOURCE_TYPES}")

    chunks = []
    for page_obj in pages:
        page_num = page_obj["page"]
        full_text = page_obj["full_text"]
        if not full_text:
            continue

        # Split by double newlines or sentence boundaries while keeping exact positions
        chunk_idx = 0
        for match in re.finditer(r'[^\n]+(?:\n(?![\n])[^\n]+)*', full_text):
            block_text = match.group(0)
            block_start = match.start()

            # Further split long blocks into ~2-sentence segments
            sentences = list(re.finditer(r'[^.!?]+[.!?]*\s*', block_text))
            buffer_text = ""
            buffer_start = None

            for sent_match in sentences:
                s_text = sent_match.group(0)
                s_start = block_start + sent_match.start()

                if buffer_start is None:
                    buffer_start = s_start
                buffer_text += s_text

                if len(buffer_text) >= 180 or sent_match == sentences[-1]:
                    clean_text = buffer_text.strip()
                    if clean_text:
                        # Compute exact start/end in full_text
                        exact_start = full_text.find(clean_text, buffer_start)
                        exact_end = exact_start + len(clean_text)

                        chunks.append({
                            "chunk_id": f"{doc_id}_p{page_num}_c{chunk_idx}",
                            "doc_id": doc_id,
                            "page": page_num,
                            "start": exact_start,
                            "end": exact_end,
                            "text": clean_text,
                            "source_type": source_type
                        })
                        chunk_idx += 1
                    buffer_text = ""
                    buffer_start = None

    return chunks