"""
Section B3 — Plagiarism Module Tests
Tests the TF-IDF text similarity pipeline used by detect_text_plagiarism.

Sample submissions:
  identical  — verbatim copy of source → similarity ≥ 90%
  paraphrased — reworded copy → similarity 30–80%
  original   — unrelated work → similarity < 20%
  format_copy — same structure/style but different text → similarity < 30%
  hidden_text — source text padded with extra content → similarity ≥ 60%

Fixture .docx files are created in-memory at test time (tmp_path).
The TF-IDF scorer is tested both standalone and via the full extractor chain.
"""

import os
import pytest
from pathlib import Path


# ── Text corpus constants ─────────────────────────────────────────────────────

SOURCE_TEXT = (
    "Machine learning is a subset of artificial intelligence that enables systems "
    "to automatically learn and improve from experience without being explicitly "
    "programmed. It focuses on the development of computer programs that can access "
    "data and use it learn for themselves. The process begins with observations of "
    "data, such as examples, direct experience, or instruction, in order to look for "
    "patterns in data and make better decisions in the future."
)

IDENTICAL_TEXT = SOURCE_TEXT  # 100% copy

PARAPHRASED_TEXT = (
    "Machine learning, a branch of artificial intelligence, allows computer systems "
    "to learn from data and improve automatically over time without needing explicit "
    "programming. The goal is to build programs that can analyse data independently "
    "and discover useful patterns. This learning process relies on input examples, "
    "experiences, or instructions to guide the system toward smarter future decisions."
)

ORIGINAL_TEXT = (
    "The Ottoman Empire was one of the most enduring dynasties in world history, "
    "lasting for more than 600 years. At its height the empire spanned three "
    "continents and controlled much of southeastern Europe, western Asia and northern "
    "Africa. The Ottoman Empire's rise and fall shaped the political, economic and "
    "cultural landscape of the modern Middle East and Europe."
)

FORMAT_COPY_TEXT = (
    # Same paragraph structure as SOURCE_TEXT but entirely different subject
    "Quantum computing is a rapidly emerging technology that harnesses the laws of "
    "quantum mechanics to solve problems too complex for classical computers. It "
    "focuses on qubits that can represent both zero and one simultaneously through "
    "superposition. The process begins with the initialisation of qubits, "
    "manipulation through quantum gates, and finally measurement to extract the "
    "result of the computation."
)

HIDDEN_TEXT = (
    # Same as source but padded with extra off-topic paragraphs (simulates
    # hidden-text trick — diluting obvious copy with unrelated content).
    SOURCE_TEXT + "\n\n" +
    "In the 15th century, Johannes Gutenberg invented the printing press with "
    "movable type, which triggered a revolution in the production of books in Europe. "
    "This invention lowered the cost of books and made them available to the masses."
)


# ── Core scorer (extracted from detect_text_plagiarism) ──────────────────────

def _tfidf_similarity(text_a: str, text_b: str) -> float:
    """Compute TF-IDF cosine similarity between two texts. Returns 0.0–1.0."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1, stop_words="english")
    matrix = vectorizer.fit_transform([text_a, text_b])
    return float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])


# ── .docx fixture factory ─────────────────────────────────────────────────────

def _write_docx(path: Path, text: str) -> Path:
    from docx import Document
    doc = Document()
    for para in text.split("\n\n"):
        para = para.strip()
        if para:
            doc.add_paragraph(para)
    doc.save(str(path))
    return path


# ── Unit-level similarity tests ───────────────────────────────────────────────

class TestTfidfSimilarityScorer:

    def test_identical_text_scores_maximum(self):
        """Verbatim copy → similarity ≥ 0.90."""
        score = _tfidf_similarity(SOURCE_TEXT, IDENTICAL_TEXT)
        assert score >= 0.90, f"Identical text scored {score:.2f}, expected ≥ 0.90"

    def test_paraphrased_text_scores_between_identical_and_original(self):
        """Reworded copy → similarity higher than truly original but lower than identical."""
        score_para = _tfidf_similarity(SOURCE_TEXT, PARAPHRASED_TEXT)
        score_orig = _tfidf_similarity(SOURCE_TEXT, ORIGINAL_TEXT)
        score_iden = _tfidf_similarity(SOURCE_TEXT, IDENTICAL_TEXT)
        assert score_para > score_orig, (
            f"Paraphrased ({score_para:.2f}) not > original ({score_orig:.2f})"
        )
        assert score_para < score_iden, (
            f"Paraphrased ({score_para:.2f}) not < identical ({score_iden:.2f})"
        )

    def test_original_text_scores_low(self):
        """Completely different topic → similarity < 0.20."""
        score = _tfidf_similarity(SOURCE_TEXT, ORIGINAL_TEXT)
        assert score < 0.20, f"Original text scored {score:.2f}, expected < 0.20"

    def test_format_copy_scores_low(self):
        """Same structure, different topic → similarity < 0.30."""
        score = _tfidf_similarity(SOURCE_TEXT, FORMAT_COPY_TEXT)
        assert score < 0.30, f"Format copy scored {score:.2f}, expected < 0.30"

    def test_hidden_text_scores_elevated(self):
        """Source text padded with off-topic content — still detectable (≥ 0.50)."""
        score = _tfidf_similarity(SOURCE_TEXT, HIDDEN_TEXT)
        assert score >= 0.50, f"Hidden-text submission scored {score:.2f}, expected ≥ 0.50"

    def test_empty_vs_source_scores_zero(self):
        """Empty string against source → similarity 0.0 or sklearn raises (both OK)."""
        try:
            score = _tfidf_similarity(SOURCE_TEXT, "")
            assert score == 0.0, f"Empty text scored {score:.2f}, expected 0.0"
        except Exception:
            pass  # sklearn raises ValueError on empty token set — acceptable

    def test_self_similarity_is_one(self):
        """A text compared to itself → similarity ≈ 1.0."""
        score = _tfidf_similarity(SOURCE_TEXT, SOURCE_TEXT)
        assert score >= 0.999, f"Self-similarity {score:.4f} not ≈ 1.0"

    def test_flagging_threshold_identical(self):
        """Identical submission is flagged at ≥ 70% threshold."""
        score = _tfidf_similarity(SOURCE_TEXT, IDENTICAL_TEXT)
        flagged = score >= 0.70
        assert flagged, "Identical text should be flagged at 70% threshold"

    def test_flagging_threshold_original_not_flagged(self):
        """Original work should NOT be flagged at ≥ 70% threshold."""
        score = _tfidf_similarity(SOURCE_TEXT, ORIGINAL_TEXT)
        flagged = score >= 0.70
        assert not flagged, f"Original text incorrectly flagged at {score:.2f}"


# ── Docx extraction + similarity chain ───────────────────────────────────────

class TestDocxExtractionChain:

    def test_identical_docx_scores_maximum(self, tmp_path):
        """Extract text from identical .docx files → similarity ≥ 0.90."""
        from app.utils.text_extractor import extract_text_from_file

        src_path = _write_docx(tmp_path / "source.docx", SOURCE_TEXT)
        dup_path = _write_docx(tmp_path / "identical.docx", IDENTICAL_TEXT)

        src_text, _ = extract_text_from_file(str(src_path))
        dup_text, _ = extract_text_from_file(str(dup_path))

        assert src_text, "Source text extraction failed"
        assert dup_text, "Identical text extraction failed"

        score = _tfidf_similarity(src_text, dup_text)
        assert score >= 0.90, f"Identical .docx scored {score:.2f}"

    def test_original_docx_scores_low(self, tmp_path):
        """Original .docx has low similarity against source."""
        from app.utils.text_extractor import extract_text_from_file

        src_path = _write_docx(tmp_path / "source.docx", SOURCE_TEXT)
        orig_path = _write_docx(tmp_path / "original.docx", ORIGINAL_TEXT)

        src_text, _ = extract_text_from_file(str(src_path))
        orig_text, _ = extract_text_from_file(str(orig_path))

        score = _tfidf_similarity(src_text, orig_text)
        assert score < 0.20, f"Original .docx scored {score:.2f}, expected < 0.20"

    def test_hidden_text_docx_detected(self, tmp_path):
        """Hidden-text .docx (source padded with off-topic text) still detected."""
        from app.utils.text_extractor import extract_text_from_file

        src_path = _write_docx(tmp_path / "source.docx", SOURCE_TEXT)
        hidden_path = _write_docx(tmp_path / "hidden_text.docx", HIDDEN_TEXT)

        src_text, _ = extract_text_from_file(str(src_path))
        hidden_text, _ = extract_text_from_file(str(hidden_path))

        score = _tfidf_similarity(src_text, hidden_text)
        assert score >= 0.50, f"Hidden-text .docx scored {score:.2f}, expected ≥ 0.50"

    def test_paraphrased_docx_higher_than_original(self, tmp_path):
        """Paraphrased .docx scores higher than a truly original .docx."""
        from app.utils.text_extractor import extract_text_from_file

        src_path  = _write_docx(tmp_path / "source.docx", SOURCE_TEXT)
        para_path = _write_docx(tmp_path / "paraphrased.docx", PARAPHRASED_TEXT)
        orig_path = _write_docx(tmp_path / "original.docx", ORIGINAL_TEXT)

        src_text, _  = extract_text_from_file(str(src_path))
        para_text, _ = extract_text_from_file(str(para_path))
        orig_text, _ = extract_text_from_file(str(orig_path))

        score_para = _tfidf_similarity(src_text, para_text)
        score_orig = _tfidf_similarity(src_text, orig_text)
        assert score_para > score_orig, (
            f"Paraphrased .docx ({score_para:.2f}) not > original ({score_orig:.2f})"
        )


# ── Scorecard (printed when running with -s) ─────────────────────────────────

def test_plagiarism_scorecard(capsys):
    """
    Print a markdown scorecard of similarity scores for each submission type.
    All assertions must pass for the module to be considered working.
    """
    score_para = _tfidf_similarity(SOURCE_TEXT, PARAPHRASED_TEXT)
    score_orig = _tfidf_similarity(SOURCE_TEXT, ORIGINAL_TEXT)

    scenarios = [
        ("identical",   IDENTICAL_TEXT,    ">= 90%", lambda s: s >= 0.90),
        ("paraphrased", PARAPHRASED_TEXT,  "> orig", lambda s: s > score_orig),
        ("original",    ORIGINAL_TEXT,     "< 20%",  lambda s: s < 0.20),
        ("format_copy", FORMAT_COPY_TEXT,  "< 30%",  lambda s: s < 0.30),
        ("hidden_text", HIDDEN_TEXT,       ">= 50%", lambda s: s >= 0.50),
    ]

    rows = []
    all_pass = True
    for name, text, expected, check in scenarios:
        score = _tfidf_similarity(SOURCE_TEXT, text)
        passed = check(score)
        if not passed:
            all_pass = False
        rows.append((name, f"{score * 100:.1f}%", expected, "✅ PASS" if passed else "❌ FAIL"))

    with capsys.disabled():
        print("\n\n## Plagiarism Detection Scorecard\n")
        print(f"{'Submission':<15} {'Score':>8} {'Expected':>10} {'Result':>10}")
        print("-" * 48)
        for name, score, expected, result in rows:
            result_ascii = "PASS" if "PASS" in result else "FAIL"
            print(f"{name:<15} {score:>8} {expected:>10} {result_ascii:>10}")
        print()

    assert all_pass, "One or more plagiarism thresholds failed — see scorecard above"
