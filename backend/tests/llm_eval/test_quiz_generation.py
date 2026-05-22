"""
Section B2 — LLM Quiz Generation Quality Test Harness
Tests the quiz generator's parser, output validation rules, and (optionally)
end-to-end generation against the live Groq API.

Structure:
  TestQuizParser      — pure unit tests for _parse_quiz_text (no LLM, no PDF)
  TestOutputValidator — validation rules applied to parsed question dicts
  TestVerbatimCopyCheck — no-copy rule: >15 word overlap flags a question
  TestLiveGeneration  — skipped unless RUN_LLM_EVAL=1 env var is set

Run modes:
  Normal CI:   pytest tests/llm_eval/test_quiz_generation.py
  Live LLM:    RUN_LLM_EVAL=1 pytest tests/llm_eval/test_quiz_generation.py -v
"""

import os
import re
import json
import textwrap
import pytest
from pathlib import Path
from typing import List, Dict, Any


# ── Mock LLM output templates ─────────────────────────────────────────────────

def _make_mock_output(n: int = 5, difficulty: str = "Easy") -> str:
    """Generate a syntactically correct mock LLM quiz response for n questions."""
    blocks = []
    for i in range(1, n + 1):
        blocks.append(
            f"{i}. What is concept {i} at {difficulty} level?\n"
            f"A. First option for question {i}\n"
            f"B. Second option for question {i}\n"
            f"C. Third option for question {i}\n"
            f"D. Fourth option for question {i}\n"
            f"Correct: A"
        )
    return "\n\n".join(blocks)


MOCK_MISSING_CORRECT = """\
1. A question with no correct answer?
A. Option alpha
B. Option beta
C. Option gamma
D. Option delta
"""

MOCK_MISSING_OPTION = """\
1. A question with only 3 options?
A. First
B. Second
C. Third
Correct: A
"""

MOCK_PARTIAL_VALID = """\
1. First valid question?
A. One
B. Two
C. Three
D. Four
Correct: B

2. Broken question (no options)

3. Second valid question?
A. Alpha
B. Beta
C. Gamma
D. Delta
Correct: C
"""

MOCK_VERBATIM_SOURCE = (
    "Machine learning is a subset of artificial intelligence that enables systems "
    "to automatically learn and improve from experience without being explicitly programmed. "
    "It focuses on the development of computer programs that can access data and use it."
)

MOCK_WITH_VERBATIM_QUESTION = f"""\
1. {MOCK_VERBATIM_SOURCE}
A. True
B. False
C. Partially true
D. None of the above
Correct: A
"""


# ── Parser helper (calls the real _parse_quiz_text without LLM) ──────────────

def _parse(mock_text: str, marks: float = None) -> List[Dict[str, Any]]:
    from app.utils.ai_quiz_generator import QuizGenerator
    gen = QuizGenerator.__new__(QuizGenerator)
    return gen._parse_quiz_text(mock_text, marks_per_question=marks)


# ── Verbatim copy check ───────────────────────────────────────────────────────

def _verbatim_overlap_words(question_text: str, source_text: str) -> int:
    """Return max contiguous-word-sequence overlap length."""
    q_words = re.sub(r"[^a-z ]", "", question_text.lower()).split()
    s_words = re.sub(r"[^a-z ]", "", source_text.lower()).split()
    max_run = 0
    for i, qw in enumerate(q_words):
        for j, sw in enumerate(s_words):
            if qw == sw:
                run = 1
                while (i + run < len(q_words) and
                       j + run < len(s_words) and
                       q_words[i + run] == s_words[j + run]):
                    run += 1
                max_run = max(max_run, run)
    return max_run


VERBATIM_THRESHOLD_WORDS = 15


# ── Tests ─────────────────────────────────────────────────────────────────────

class TestQuizParser:

    def test_parses_5_valid_questions(self):
        """Parser extracts exactly 5 questions from 5-block mock output."""
        questions = _parse(_make_mock_output(5))
        assert len(questions) == 5

    def test_parses_10_valid_questions(self):
        questions = _parse(_make_mock_output(10))
        assert len(questions) == 10

    def test_each_question_has_required_fields(self):
        """All parsed questions have question_text, options dict, correct_answer."""
        questions = _parse(_make_mock_output(3))
        for q in questions:
            assert "question_text" in q and q["question_text"]
            assert "options" in q and isinstance(q["options"], dict)
            assert "correct_answer" in q and q["correct_answer"] in "ABCD"

    def test_each_question_has_four_options(self):
        questions = _parse(_make_mock_output(4))
        for q in questions:
            assert len(q["options"]) == 4
            assert set(q["options"].keys()) == {"A", "B", "C", "D"}

    def test_marks_attached_when_provided(self):
        questions = _parse(_make_mock_output(3), marks=2.0)
        for q in questions:
            assert q.get("marks") == 2.0

    def test_missing_correct_answer_skips_question(self):
        """Question without 'Correct: X' line should be dropped."""
        questions = _parse(MOCK_MISSING_CORRECT)
        assert len(questions) == 0

    def test_missing_option_skips_question(self):
        """Question without all 4 options should be dropped."""
        questions = _parse(MOCK_MISSING_OPTION)
        assert len(questions) == 0

    def test_partial_block_only_valid_parsed(self):
        """Only structurally complete questions are returned; broken ones skipped."""
        questions = _parse(MOCK_PARTIAL_VALID)
        assert len(questions) == 2  # blocks 1 and 3 are valid
        texts = [q["question_text"] for q in questions]
        assert any("First valid" in t for t in texts)
        assert any("Second valid" in t for t in texts)

    def test_correct_answer_is_valid_letter(self):
        """Correct answer must be one of A, B, C, D."""
        questions = _parse(_make_mock_output(5))
        for q in questions:
            assert q["correct_answer"] in {"A", "B", "C", "D"}

    def test_question_numbering_preserved(self):
        questions = _parse(_make_mock_output(3))
        for i, q in enumerate(questions, 1):
            assert q["question_number"] == i


class TestOutputValidator:
    """
    Validation rules applied to quiz outputs — mirror the criteria in B2 guide.
    Each test represents one row from the D3 LLM Evaluation Rubric.
    """

    def _valid_questions(self, n=5):
        return _parse(_make_mock_output(n))

    def test_all_questions_have_correct_answer(self):
        """100% of questions must have a correct answer set."""
        questions = self._valid_questions(5)
        assert all(q["correct_answer"] for q in questions)

    def test_question_count_matches_request(self):
        """Parser returns exactly n questions when mock output has n valid blocks."""
        for n in [3, 5, 8, 10]:
            questions = _parse(_make_mock_output(n))
            assert len(questions) == n, f"Expected {n}, got {len(questions)}"

    def test_all_options_non_empty(self):
        """Every option text must be non-empty."""
        questions = self._valid_questions(5)
        for q in questions:
            for letter, text in q["options"].items():
                assert text.strip(), f"Option {letter} is empty in question {q['question_number']}"

    def test_question_text_non_empty(self):
        questions = self._valid_questions(5)
        for q in questions:
            assert q["question_text"].strip(), "Empty question text"

    def test_marks_default_to_one(self):
        """When no max_marks given, each question gets marks=1.0."""
        questions = self._valid_questions(3)
        for q in questions:
            assert q.get("marks") == 1.0

    def test_difficulty_levels_accepted(self):
        """Parser works for all 4 UniWise difficulty labels."""
        for difficulty in ["Easy", "Conceptual", "Scenario-based", "Logical"]:
            questions = _parse(_make_mock_output(2, difficulty=difficulty))
            assert len(questions) == 2, f"Failed for difficulty={difficulty}"


class TestVerbatimCopyCheck:
    """
    No question text should be a verbatim copy of the source material
    (>15 contiguous words overlap).
    """

    def test_verbatim_question_detected(self):
        """A question text that IS a verbatim copy triggers the overlap check."""
        overlap = _verbatim_overlap_words(MOCK_VERBATIM_SOURCE, MOCK_VERBATIM_SOURCE)
        assert overlap > VERBATIM_THRESHOLD_WORDS, (
            f"Same-text overlap should be > {VERBATIM_THRESHOLD_WORDS}, got {overlap}"
        )

    def test_original_question_not_flagged(self):
        """A genuinely original question has < 15 word overlap."""
        question = "Which of the following best describes supervised learning?"
        overlap = _verbatim_overlap_words(question, MOCK_VERBATIM_SOURCE)
        assert overlap <= VERBATIM_THRESHOLD_WORDS, (
            f"Original question flagged with overlap {overlap}"
        )

    def test_mock_questions_not_verbatim_copies(self):
        """Mock generated questions (test data) are not verbatim copies of source."""
        questions = _parse(_make_mock_output(5))
        for q in questions:
            overlap = _verbatim_overlap_words(q["question_text"], MOCK_VERBATIM_SOURCE)
            assert overlap <= VERBATIM_THRESHOLD_WORDS, (
                f"Question {q['question_number']} flagged: {overlap} word overlap"
            )

    def test_verbatim_question_from_mock_with_verbatim(self):
        """Parser still extracts the question even if verbatim — detection is caller's job."""
        questions = _parse(MOCK_WITH_VERBATIM_QUESTION)
        assert len(questions) == 1
        # Now apply the check — should flag it
        overlap = _verbatim_overlap_words(questions[0]["question_text"], MOCK_VERBATIM_SOURCE)
        assert overlap > VERBATIM_THRESHOLD_WORDS


# ── Live LLM Tests (skipped unless RUN_LLM_EVAL=1) ──────────────────────────

LIVE_EVAL = os.environ.get("RUN_LLM_EVAL") == "1"
skip_live = pytest.mark.skipif(not LIVE_EVAL, reason="Set RUN_LLM_EVAL=1 to run live LLM tests")


def _make_sample_pdf(tmp_path: Path, filename: str, content: str) -> str:
    """Create a minimal PDF from text via pypdf (no reportlab needed)."""
    from pypdf import PdfWriter
    from pypdf.generic import NameObject, DecodedStreamObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)

    # Write plain text as content stream
    stream = DecodedStreamObject()
    stream.set_data(
        f"BT /F1 12 Tf 50 750 Td ({content[:500]}) Tj ET".encode()
    )
    # Wrap in minimal page — use txt fallback instead since PDF font embedding is complex
    txt_path = tmp_path / filename.replace(".pdf", ".txt")
    txt_path.write_text(content, encoding="utf-8")
    return str(txt_path)


@skip_live
class TestLiveGeneration:
    """
    End-to-end quiz generation against the live Groq API.
    Requires GROQ_API_KEY in environment and RUN_LLM_EVAL=1.
    """
    DIFFICULTIES = ["Easy", "Conceptual", "Scenario-based", "Logical"]

    @pytest.fixture
    def sample_pdf(self, tmp_path):
        content = textwrap.dedent("""
            Introduction to Machine Learning

            Machine learning is a branch of artificial intelligence. It enables computers to
            learn from data without being explicitly programmed. There are three main types:
            supervised learning, unsupervised learning, and reinforcement learning.

            Supervised learning uses labeled training data. The model learns to map inputs to
            outputs. Common algorithms include linear regression, decision trees, and neural networks.

            Unsupervised learning finds patterns in unlabeled data. Clustering and dimensionality
            reduction are common techniques. K-means and PCA are widely used.

            Reinforcement learning trains agents via reward signals. The agent takes actions in
            an environment and receives feedback. Deep Q-Networks and policy gradient methods
            are popular approaches.
        """).strip()
        return _make_sample_pdf(tmp_path, "ml_lecture.pdf", content)

    @pytest.mark.parametrize("difficulty", ["Easy", "Conceptual", "Scenario-based", "Logical"])
    def test_live_generation_all_difficulties(self, sample_pdf, difficulty):
        """Generate 3 questions at each difficulty level and validate output."""
        from app.utils.ai_quiz_generator import generate_quiz_from_pdf

        result = generate_quiz_from_pdf(
            pdf_path=sample_pdf,
            num_questions=3,
            difficulty=difficulty,
            course_name="Machine Learning 101",
            topic="machine learning types",
        )

        questions = result["questions"]
        assert len(questions) >= 1, f"No questions generated at {difficulty}"

        for q in questions:
            assert q["question_text"].strip(), "Empty question text"
            assert len(q["options"]) == 4, "Not 4 options"
            assert q["correct_answer"] in "ABCD", "Invalid correct answer"

            # Verbatim copy check
            source = result.get("raw_text", "")
            overlap = _verbatim_overlap_words(q["question_text"], source)
            assert overlap <= VERBATIM_THRESHOLD_WORDS, (
                f"Verbatim copy in {difficulty} question: {overlap} words"
            )

    def test_live_scorecard(self, sample_pdf, capsys):
        """Generate quizzes at all 4 difficulty levels and print a scorecard."""
        from app.utils.ai_quiz_generator import generate_quiz_from_pdf
        import time

        rows = []
        for diff in self.DIFFICULTIES:
            t0 = time.time()
            result = generate_quiz_from_pdf(
                pdf_path=sample_pdf,
                num_questions=3,
                difficulty=diff,
                course_name="Machine Learning 101",
                topic="machine learning",
            )
            elapsed = time.time() - t0
            qs = result["questions"]
            all_valid = all(
                q["question_text"] and len(q["options"]) == 4 and q["correct_answer"]
                for q in qs
            )
            rows.append((diff, len(qs), f"{elapsed:.1f}s", "PASS" if all_valid else "FAIL"))

        with capsys.disabled():
            print("\n\n## LLM Quiz Generation Scorecard\n")
            print(f"{'Difficulty':<18} {'Questions':>10} {'Time':>8} {'Result':>8}")
            print("-" * 48)
            for diff, count, t, result in rows:
                print(f"{diff:<18} {count:>10} {t:>8} {result:>8}")
            print()
