"""Generate realistic sample PDF, DOCX, PPTX, XLSX, and TXT files for testing & local demos."""
from pathlib import Path
import fitz
from docx import Document as DocxDoc
from pptx import Presentation
from openpyxl import Workbook

OUT_DIR = Path(__file__).resolve().parents[1] / "sample_docs"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def create_all():
    # 1. Sample PDF (Research Paper style)
    pdf_path = OUT_DIR / "hybrid_rag_architecture_paper.pdf"
    doc = fitz.open()
    pages_content = [
        (
            "Hybrid Retrieval-Augmented Generation for Enterprise Documents",
            "Abstract\n\nThis research paper evaluates Hybrid Retrieval-Augmented Generation (RAG) combining dense semantic embeddings with BM25 lexical search using Reciprocal Rank Fusion (RRF). Across enterprise PDF, DOCX, and spreadsheet corpora, Hybrid RAG improves Mean Reciprocal Rank (MRR) by 18.4% over dense-only retrieval while maintaining average retrieval latency under 45 ms.\n\n1. Research Problem & Objectives\nModern NLP assistants frequently hallucinate facts when answering questions over long technical documents. Our objectives are: (a) preserve exact page-level citation provenance, (b) reduce unsupported claims via grounded answer validation, and (c) optimize memory usage for consumer laptops with 8 GB RAM."
        ),
        (
            "2. Methodology & Chunking Strategy",
            "Intelligent Chunking and Overlap\nDocuments are parsed page-by-page using PyMuPDF, python-docx, python-pptx, and openpyxl. Text is split into sentence-aware chunks of 800 characters with a 120-character chunk overlap. Chunk overlap preserves semantic context across paragraph and sentence boundaries so definitions and equations are not severed.\n\nHybrid Retrieval and Reranking\nCandidate passages are scored independently by SentenceTransformer cosine similarity (semantic search) and BM25Okapi term frequency (keyword search). Reciprocal Rank Fusion (RRF) merges the two ranked lists using score = 1 / (60 + rank). Optionally, a cross-encoder reranker refines the top 15 candidates."
        ),
        (
            "3. Evaluation Metrics, Security & Limitations",
            "Evaluation Framework\nRetrieval quality is measured with Precision@K, Recall@K, Mean Reciprocal Rank (MRR), retrieval latency (ms), and context relevance. Generation faithfulness checks whether claims are supported by retrieved source passages.\n\nPrompt Injection Protection\nUntrusted document content is strictly isolated inside XML data delimiters and treated as data rather than executable instructions. Any prompt injection pattern inside a document is flagged before LLM synthesis.\n\nLimitations & Future Work\nScanned PDFs require Tesseract OCR installed on the host system. Future work includes table-aware multi-hop reasoning and multilingual dense retrieval."
        ),
    ]
    for title, body in pages_content:
        page = doc.new_page()
        page.insert_text((50, 60), title, fontsize=15, fontname="helv")
        rect = fitz.Rect(50, 95, 545, 760)
        page.insert_textbox(rect, body, fontsize=11, fontname="helv")
    doc.set_metadata({"title": "Hybrid RAG Architecture Paper", "author": "DocuMind Research Team"})
    doc.save(str(pdf_path))
    doc.close()

    # 2. Sample DOCX (Study Guide)
    docx_path = OUT_DIR / "nlp_transformer_study_guide.docx"
    d = DocxDoc()
    d.add_heading("Chapter 1: Transformer Architecture & Self-Attention", level=1)
    d.add_paragraph(
        "The Transformer architecture introduced in 'Attention Is All You Need' replaced recurrent layers with "
        "Multi-Head Self-Attention. Each token computes Query (Q), Key (K), and Value (V) vectors. Scaled dot-product "
        "attention computes softmax((Q * K^T) / sqrt(d_k)) * V."
    )
    d.add_heading("Chapter 2: Fine-Tuning vs. RAG", level=1)
    d.add_paragraph(
        "Fine-tuning updates model weights to adapt style or domain behavior, whereas Retrieval-Augmented Generation "
        "(RAG) injects up-to-date external knowledge at inference time without retraining. RAG is preferred when "
        "accurate citations, rapid document updates, and workspace isolation are required."
    )
    tbl = d.add_table(rows=3, cols=3)
    hdr = tbl.rows[0].cells
    hdr[0].text, hdr[1].text, hdr[2].text = "Approach", "Update Speed", "Citation Accuracy"
    r1 = tbl.rows[1].cells
    r1[0].text, r1[1].text, r1[2].text = "RAG", "Instant (reindex)", "High (exact page)"
    r2 = tbl.rows[2].cells
    r2[0].text, r2[1].text, r2[2].text = "Fine-Tuning", "Slow (retrain)", "Low (parametric)"
    d.save(str(docx_path))

    # 3. Sample PPTX
    pptx_path = OUT_DIR / "documind_overview_deck.pptx"
    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[1])
    s1.shapes.title.text = "DocuMind AI Platform Overview"
    s1.placeholders[1].text = "Hybrid Architecture: Local NLP Processing + External LLM API\nExact page-level citations and grounded QA"
    s2 = prs.slides.add_slide(prs.slide_layouts[1])
    s2.shapes.title.text = "Core Intelligence Capabilities"
    s2.placeholders[1].text = "Semantic, Keyword & Hybrid Search\nAI Study Assistant: Notes, Quizzes, Flashcards\nResearch Matrix & Knowledge Graph"
    prs.save(str(pptx_path))

    # 4. Sample XLSX (Benchmark Data)
    xlsx_path = OUT_DIR / "nlp_model_benchmarks.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Benchmarks"
    ws.append(["Model", "F1 Score", "MRR", "Avg Latency (ms)", "RAM Usage (GB)"])
    ws.append(["BM25 Baseline", 0.72, 0.68, 12.4, 0.2])
    ws.append(["Dense MiniLM-L6-v2", 0.81, 0.79, 28.1, 0.9])
    ws.append(["Hybrid RRF (DocuMind)", 0.88, 0.86, 41.5, 1.1])
    ws.append(["Transformer + Reranker", 0.91, 0.90, 96.2, 2.4])
    wb.save(str(xlsx_path))

    # 5. Sample TXT
    txt_path = OUT_DIR / "research_notes_summary.txt"
    txt_path.write_text(
        "Research Notes: Document Intelligence\n\n"
        "Key Finding: Combining BM25 keyword retrieval with dense semantic vectors handles both exact acronyms "
        "(like F1, MRR, and API error codes) and paraphrased conceptual queries.\n\n"
        "Security Note: Always validate file types, sanitize filenames to prevent path traversal, and isolate "
        "vector indexes by workspace_id so documents from one project never leak into another.\n",
        encoding="utf-8",
    )
    print(f"Sample documents created in: {OUT_DIR}")


if __name__ == "__main__":
    create_all()
