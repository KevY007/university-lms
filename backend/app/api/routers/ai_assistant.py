"""
AI Assistant API Router
Provides endpoints for AI-powered quiz and assignment generation
"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
from typing import Annotated, Optional, Any
from pydantic import BaseModel, Field
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal
import tempfile
import base64
import re
import shutil
from uuid import uuid4

from app.core import llm
from app.core.dependencies import get_db
from app.core.ai_access import enforce_ai_access
from app.core.settings import config
from app.core.storage import get_storage, tenant_key
from app.utils.constant.globals import UserRole


def _resolve_upload_path(location: str) -> Optional[Path]:
    """Resolve a CourseUpload.location to a local Path through the active storage
    provider, downloading from Supabase to local cache if needed.

    Handles both formats: new keys (`course_uploads/X/Y.ext`) and legacy local
    paths (`data/course_uploads/X/Y.ext`, possibly with backslashes).
    """
    if not location:
        return None
    key = location.replace("\\", "/").lstrip("/")
    if key.startswith("data/"):
        key = key[len("data/"):]
    p = get_storage().resolve(key)
    if p and p.exists():
        return p
    return None
from app.models.course_upload import CourseUpload as CourseUploadModel
from app.api.functions import auth as auth_functions
from app.api.functions import course_upload as upload_functions
from app.api.functions import quiz as quiz_functions
from app.api.functions import assignment as assignment_functions
from app.utils.ai_quiz_generator import generate_quiz_from_pdf
from app.utils.ai_assignment_generator import AssignmentGenerator
from app.utils.docx_generator import (
    create_assignment_docx,
    create_solution_docx,
    create_exam_docx,
    create_exam_marking_key_docx,
)
from app.schemas.quiz import QuizCreate, QuizQuestionCreate, QuizOptionCreate
from app.schemas.assignment import AssignmentCreate
from app.schemas.course_upload import CourseUploadCreate


router = APIRouter(tags=["AI Assistant"])


class QuizGenerationRequest(BaseModel):
    """Request model for quiz generation"""
    course_upload_id: int = Field(..., description="ID of the PDF course material")
    num_questions: int = Field(5, ge=1, le=50, description="Number of questions (1-50)")
    max_marks: Optional[int] = Field(None, ge=1, description="Maximum marks for the quiz")
    quiz_name: Optional[str] = Field("Quiz", description="Name of the quiz")
    quiz_description: Optional[str] = Field(None, description="Description of the quiz")
    difficulty: Optional[str] = Field("Medium", description="Difficulty level: Easy, Medium, or Hard")
    question_type: Optional[str] = Field("Theoretical Based", description="Question type: Theoretical Based or Scenario Based")
    emphasize: Optional[str] = Field(None, description="Optional emphasis/focus areas for AI")
    deadline: datetime = Field(..., description="Quiz deadline")
    lock_after_deadline: bool = Field(True, description="Lock quiz after deadline")
    time_limit_minutes: Optional[int] = Field(None, ge=1, description="Time limit in minutes")
    topic: Optional[str] = Field("the course material", description="Topic for quiz generation")


class QuizQuestion(BaseModel):
    """Model for a single quiz question"""
    question_number: int
    question_text: str
    options: dict[str, str]  # A, B, C, D
    correct_answer: str
    marks: float


class QuizGenerationResponse(BaseModel):
    """Response model for quiz generation"""
    questions: list[QuizQuestion]
    total_questions: int
    marks_per_question: Optional[float]
    total_marks: int
    raw_text: str
    quiz_id: Optional[int] = None
    status: str = "draft"  # AI quizzes are saved as drafts until the teacher publishes them
    model: Optional[str] = None
    sources: list[dict] = []


class AssignmentGenerationRequest(BaseModel):
    """Request model for assignment generation"""
    course_upload_id: int = Field(..., description="ID of the PDF course material")
    num_questions: int = Field(5, ge=1, le=50, description="Number of questions (1-50)")
    max_marks: int = Field(..., ge=1, description="Maximum marks for the assignment")
    assignment_name: Optional[str] = Field("Assignment", description="Name of the assignment")
    assignment_description: Optional[str] = Field(None, description="Description of the assignment")
    difficulty: Optional[str] = Field("Medium", description="Difficulty level: Easy, Medium, or Hard")
    question_type: Optional[str] = Field("Theoretical Based", description="Question type: Theoretical Based or Scenario Based")
    emphasize: Optional[str] = Field(None, description="Optional emphasis/focus areas for AI")
    deadline: datetime = Field(..., description="Assignment deadline")
    topic: Optional[str] = Field("the course material", description="Topic for assignment generation")
    requires_handwriting: bool = Field(False, description="Whether assignment requires handwritten submission (needs the handwriting verification add-on)")


class AssignmentQuestion(BaseModel):
    """Model for a single assignment question"""
    question_number: int
    question_text: str


class AssignmentGenerationResponse(BaseModel):
    """Response model for assignment generation"""
    assignment_id: int
    questions: list[AssignmentQuestion]
    total_questions: int
    total_marks: int
    file_path: str
    solution_file_name: str
    solution_file_base64: str
    status: str = "draft"  # saved as a draft until the teacher publishes it


class ExamMCQQuestion(BaseModel):
    question_number: int
    question_text: str
    options: dict[str, str]
    correct_answer: str
    marks: float


class ExamWrittenQuestion(BaseModel):
    question_number: int
    question_text: str
    marks: float


class ExamGenerationRequest(BaseModel):
    course_upload_ids: list[int] = Field(..., min_length=1, description="One or more PDF course material IDs")
    exam_name: str = Field("Mid Term Exam", description="Exam paper name")
    exam_description: Optional[str] = Field(None, description="Optional exam description")
    total_marks: int = Field(..., ge=1, description="Total marks for the exam")
    difficulty: Optional[str] = Field("Medium", description="Difficulty level: Easy, Medium, or Hard")
    include_mcq: bool = Field(True, description="Include MCQ section")
    include_scenario_written: bool = Field(True, description="Include scenario-based written section")
    include_conceptual_written: bool = Field(True, description="Include conceptual/theoretical written section")
    num_mcq_questions: int = Field(10, ge=0, le=100, description="Target number of MCQs")
    num_scenario_questions: int = Field(3, ge=0, le=50, description="Target number of scenario-based written questions")
    num_conceptual_questions: int = Field(3, ge=0, le=50, description="Target number of conceptual written questions")
    additional_instructions: Optional[str] = Field(None, description="Extra free-text instructions for exam generation")
    emphasize: Optional[str] = Field(None, description="Additional emphasis for the AI model")
    topic: Optional[str] = Field("the course material", description="Topic focus for retrieval")
    duration_minutes: Optional[int] = Field(None, ge=1, description="Duration in minutes")
    include_marking_key: bool = Field(True, description="Include downloadable marking key DOCX")


class ExamGenerationResponse(BaseModel):
    exam_name: str
    total_marks: int
    file_name: str
    file_base64: str
    marking_key_file_name: Optional[str] = None
    marking_key_file_base64: Optional[str] = None
    sections: dict[str, Any]
    raw_text: str


def _difficulty_instruction(difficulty: str) -> str:
    level = (difficulty or "Medium").strip().lower()
    if level == "easy":
        return "Use straightforward recall and foundational understanding."
    if level == "hard":
        return "Use analysis, synthesis, and application in unfamiliar scenarios."
    return "Balance understanding, application, and light analysis."


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", (value or "Exam").strip()).strip("_") or "Exam"


def _split_marking_key(marking_key_text: str) -> dict[str, str]:
    if not marking_key_text:
        return {"mcq": "", "scenario": "", "conceptual": ""}
    lower_text = marking_key_text.lower()
    parts = {"mcq": "", "scenario": "", "conceptual": ""}
    markers = [
        ("mcq", lower_text.find("mcq")),
        ("scenario", lower_text.find("scenario")),
        ("conceptual", lower_text.find("conceptual")),
    ]
    markers = [(k, idx) for k, idx in markers if idx != -1]
    if not markers:
        return {"mcq": marking_key_text.strip(), "scenario": "", "conceptual": ""}
    markers.sort(key=lambda item: item[1])
    for i, (key, start) in enumerate(markers):
        end = markers[i + 1][1] if i + 1 < len(markers) else len(marking_key_text)
        parts[key] = marking_key_text[start:end].strip()
    return parts


def _redistribute_exam_marks(parsed: dict[str, Any], total_marks: int) -> dict[str, Any]:
    all_questions: list[dict[str, Any]] = []
    for section_name in ["mcq_questions", "scenario_questions", "conceptual_questions"]:
        all_questions.extend(parsed.get(section_name, []))

    if not all_questions:
        return parsed

    base_marks = total_marks // len(all_questions)
    remainder = total_marks % len(all_questions)
    for index, question in enumerate(all_questions):
        question["marks"] = float(base_marks + (1 if index < remainder else 0))
    return parsed


def _parse_exam_response(raw_text: str) -> dict[str, Any]:
    def extract(name: str) -> str:
        pattern = rf"===\s*{name}\s*===(.*?)(?===\s*[A-Z_]+\s*===|$)"
        match = re.search(pattern, raw_text, flags=re.DOTALL | re.IGNORECASE)
        return match.group(1).strip() if match else ""

    mcq_block = extract("MCQ")
    scenario_block = extract("WRITTEN_SCENARIO")
    conceptual_block = extract("WRITTEN_CONCEPTUAL")
    key_block = extract("MARKING_KEY")

    mcqs: list[dict[str, Any]] = []
    if mcq_block:
        mcq_pattern = re.compile(
            r"(\d+)\.\s*(.*?)\nA\)\s*(.*?)\nB\)\s*(.*?)\nC\)\s*(.*?)\nD\)\s*(.*?)\nCorrect:\s*([ABCD])\s*\nMarks:\s*([0-9]*\.?[0-9]+)",
            re.DOTALL | re.IGNORECASE,
        )
        for match in mcq_pattern.finditer(mcq_block):
            mcqs.append({
                "question_number": int(match.group(1)),
                "question_text": match.group(2).strip(),
                "options": {
                    "A": match.group(3).strip(),
                    "B": match.group(4).strip(),
                    "C": match.group(5).strip(),
                    "D": match.group(6).strip(),
                },
                "correct_answer": match.group(7).upper(),
                "marks": float(match.group(8)),
            })

    def parse_written(block: str) -> list[dict[str, Any]]:
        written: list[dict[str, Any]] = []
        if not block:
            return written
        q_pattern = re.compile(r"(\d+)\.\s*(.*?)\nMarks:\s*([0-9]*\.?[0-9]+)", re.DOTALL | re.IGNORECASE)
        for match in q_pattern.finditer(block):
            written.append({
                "question_number": int(match.group(1)),
                "question_text": match.group(2).strip(),
                "marks": float(match.group(3)),
            })
        return written

    return {
        "mcq_questions": mcqs,
        "scenario_questions": parse_written(scenario_block),
        "conceptual_questions": parse_written(conceptual_block),
        "marking_key_text": key_block,
    }


def _generate_exam_from_pdfs(upload_ids_and_paths: list[tuple], request: ExamGenerationRequest, course_name: str) -> dict[str, Any]:
    from app.utils.embedding_store import load_course_retriever

    if not llm.llm_available("generation"):
        raise llm.LLMNotConfigured("No API key configured for the AI generation models")

    retriever = load_course_retriever(upload_ids_and_paths, k=8)
    if not retriever:
        raise ValueError("No content found in selected PDFs")

    context_docs = retriever.invoke(request.topic or "the course material")
    # Keep the prompt inside Groq's free-tier budget in case Gemini is rate limited.
    context_text = "\n\n".join(llm.fit_chunks([doc.page_content for doc in context_docs], 3500))

    if not context_text.strip():
        raise ValueError("No relevant context found from selected materials")

    if not (request.include_mcq or request.include_scenario_written or request.include_conceptual_written):
        raise ValueError("Select at least one question section for exam generation")

    section_rules = []
    if request.include_mcq:
        section_rules.append(
            f"""===MCQ===
Generate exactly {request.num_mcq_questions} MCQs.
Format each as:
1. Question text
A) Option A
B) Option B
C) Option C
D) Option D
Correct: A|B|C|D
Marks: <number>"""
        )
    if request.include_scenario_written:
        section_rules.append(
            f"""===WRITTEN_SCENARIO===
Generate exactly {request.num_scenario_questions} scenario-based written questions.
Format each as:
1. Question text
Marks: <number>"""
        )
    if request.include_conceptual_written:
        section_rules.append(
            f"""===WRITTEN_CONCEPTUAL===
Generate exactly {request.num_conceptual_questions} conceptual/theoretical written questions.
Format each as:
1. Question text
Marks: <number>"""
        )

    prompt = f"""
You are generating a professional exam paper for {course_name}.
Exam title: {request.exam_name}
Total marks target: {request.total_marks}
Difficulty instruction: {_difficulty_instruction(request.difficulty or "Medium")}
Topic focus: {request.topic or "the course material"}
Emphasize: {request.emphasize or "None"}
Additional instructions: {request.additional_instructions or "None"}

Use ONLY this material context:
{context_text}

Requirements:
- Produce a mixed exam by default, but strictly follow enabled sections below.
- Ensure marks can be distributed across the entire exam as one paper total.
- Distribute marks according to difficulty level of the question, one section can have questions with different marks.
- Keep questions clear, exam-appropriate, and non-repetitive.
- Return ONLY the exact sections below, in this exact order.

{chr(10).join(section_rules)}
===MARKING_KEY===
Provide:
1) MCQ answer key by number (if MCQ exists)
2) concise marking points for written sections.
"""

    n_questions = request.num_mcq_questions + request.num_scenario_questions + request.num_conceptual_questions
    result = llm.complete(
        "generation",
        [{"role": "user", "content": prompt}],
        max_tokens=min(8000, 800 + 220 * max(n_questions, 1)),
        temperature=0.4,
        strict_output=True,
    )
    raw_text = result.text
    parsed = _parse_exam_response(raw_text)

    total_questions = (
        len(parsed["mcq_questions"])
        + len(parsed["scenario_questions"])
        + len(parsed["conceptual_questions"])
    )
    if total_questions == 0:
        raise ValueError("Failed to parse generated exam. Please retry with clearer instructions.")

    parsed = _redistribute_exam_marks(parsed, request.total_marks)

    return {
        "raw_text": raw_text,
        "parsed": parsed,
    }


@router.post("/generate-quiz/", response_model=QuizGenerationResponse)
async def generate_quiz(
    request: QuizGenerationRequest,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """
    Generate a multiple-choice quiz from a PDF course material using AI
    
    Only Faculty can generate quizzes for their own courses.
    The PDF must be a course material already uploaded to the system.
    """
    # Verify user is faculty
    if current_user.role != UserRole.FACULTY:
        raise HTTPException(
            status_code=403,
            detail="Only faculty can generate quizzes"
        )
    enforce_ai_access(db, current_user, "generate")

    # Get the course upload (PDF file)
    try:
        upload = await upload_functions.get_course_upload_with_details(
            db, 
            request.course_upload_id
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=404,
            detail=f"Course material not found: {str(e)}"
        )
    
    # Verify it's a PDF file
    if not upload.name.lower().endswith('.pdf'):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files can be used for quiz generation"
        )
    
    # Verify file exists (resolves through storage provider, downloading from Supabase if needed)
    pdf_path = _resolve_upload_path(upload.location)
    if not pdf_path:
        raise HTTPException(
            status_code=404,
            detail="PDF file not found on server"
        )
    
    # Verify faculty owns the course
    from app.api.functions import course as course_functions
    course = await course_functions.get_course_by_id(db, upload.course_id)
    if course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only generate quizzes for your own courses"
        )
    
    # Generate quiz using AI
    try:
        print(f"\n{'='*60}")
        print(f"[API] Quiz Generation Request")
        print(f"{'='*60}")
        print(f"[API] User: {current_user.email} (Role: {current_user.role})")
        print(f"[API] PDF: {upload.name}")
        print(f"[API] Path: {pdf_path}")
        print(f"[API] Questions: {request.num_questions}")
        print(f"[API] Max Marks: {request.max_marks}")
        print(f"[API] Quiz Name: {request.quiz_name}")
        print(f"[API] Quiz Description: {request.quiz_description}")
        print(f"[API] Difficulty: {request.difficulty}")
        print(f"[API] Emphasize: {request.emphasize}")
        print(f"[API] Deadline: {request.deadline}")
        print(f"[API] Lock After Deadline: {request.lock_after_deadline}")
        print(f"[API] Time Limit: {request.time_limit_minutes} minutes")
        print(f"[API] Topic: {request.topic}")
        print(f"{'='*60}\n")
        
        result = await run_in_threadpool(
            generate_quiz_from_pdf,
            pdf_path=str(pdf_path),
            num_questions=request.num_questions,
            max_marks=request.max_marks,
            course_name=course.name,
            difficulty=request.difficulty,
            question_type=request.question_type,
            emphasize=request.emphasize,
            topic=request.topic,
            upload_id=request.course_upload_id,
        )
        
        print(f"\n{'='*60}")
        print(f"[API] Quiz Generation SUCCESS")
        print(f"[API] Generated {result['total_questions']} questions")
        print(f"[API] Total marks: {result['total_marks']}")
        print(f"{'='*60}\n")
        
        # Create quiz in database
        print(f"[API] Saving quiz to database...")
        quiz_questions = []
        for q in result['questions']:
            # Create options
            options = []
            for letter, text in q['options'].items():
                options.append(QuizOptionCreate(
                    option_text=f"{letter}. {text}",
                    is_correct=(letter == q['correct_answer']),
                    order=ord(letter) - ord('A') + 1
                ))
            
            quiz_questions.append(QuizQuestionCreate(
                question_text=q['question_text'],
                marks=Decimal(str(q['marks'])),
                order=q['question_number'],
                options=options
            ))
        
        quiz_create = QuizCreate(
            course_id=upload.course_id,
            title=request.quiz_name or "Quiz",
            description=request.quiz_description or None,
            deadline=request.deadline,
            lock_after_deadline=request.lock_after_deadline,
            total_marks=Decimal(str(result['total_marks'])),
            time_limit_minutes=request.time_limit_minutes,
            questions=quiz_questions,
            status="draft",  # teacher reviews and publishes before students can see it
        )
        
        created_quiz = quiz_functions.create_quiz(db, quiz_create, current_user.id)
        print(f"[API] Quiz saved to database with ID: {created_quiz.id}")

        from app.utils.audit import log_audit
        log_audit(
            user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
            action="GENERATE", resource_type="QUIZ", resource_id=created_quiz.id,
            resource_name=request.quiz_name, course_id=upload.course_id,
            details={"num_questions": result["total_questions"], "difficulty": request.difficulty, "source_upload_id": request.course_upload_id, "status": "draft", "model": result.get("model")},
        )
        return QuizGenerationResponse(
            **{k: v for k, v in result.items() if k in QuizGenerationResponse.model_fields},
            quiz_id=created_quiz.id,
            status="draft",
        )

    except HTTPException:
        raise
    except llm.LLMError as e:
        print(f"[API ERROR] Quiz generation: AI unavailable ({type(e).__name__})")
        raise llm.to_http_exception(e)
    except FileNotFoundError as e:
        print(f"[API ERROR] File not found: {str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        print(f"[API ERROR] Value error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        print(f"[API ERROR] Quiz generation failed: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail="Quiz generation failed. Please try again."
        )


@router.post("/generate-assignment/", response_model=AssignmentGenerationResponse)
async def generate_assignment(
    request: AssignmentGenerationRequest,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """
    Generate an assignment from a PDF course material using AI and create DOCX files
    
    Only Faculty can generate assignments for their own courses.
    The PDF must be a course material already uploaded to the system.
    This creates both an assignment file and a solution file.
    """
    # Verify user is faculty
    if current_user.role != UserRole.FACULTY:
        raise HTTPException(
            status_code=403,
            detail="Only faculty members can generate assignments"
        )
    if request.requires_handwriting:
        # Handwriting verification is a per-institution add-on: refuse before any AI call is spent
        assignment_functions.ensure_handwriting_allowed(db, current_user.institution_id)
    enforce_ai_access(db, current_user, "generate")

    try:
        print(f"\n{'='*50}")
        print(f"[API] Assignment Generation Request")
        print(f"[API] Course Upload ID: {request.course_upload_id}")
        print(f"[API] Assignment Name: {request.assignment_name}")
        print(f"[API] Number of Questions: {request.num_questions}")
        print(f"[API] Max Marks: {request.max_marks}")
        print(f"[API] Difficulty: {request.difficulty}")
        print(f"[API] Emphasize: {request.emphasize}")
        print(f"[API] Deadline: {request.deadline}")
        
        # Get the uploaded course material
        upload = await upload_functions.get_course_upload_by_id(db, request.course_upload_id)
        if not upload:
            raise HTTPException(status_code=404, detail="Course material not found")
        
        # Verify the material belongs to faculty's course
        from app.api.functions import course as course_functions
        course = await course_functions.get_course_with_instructor(db, upload.course_id)
        if not course or course.instructor_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="You can only generate assignments for your own courses"
            )
        
        # Verify it's a PDF file
        if not upload.location.lower().endswith('.pdf'):
            raise HTTPException(
                status_code=400,
                detail="Only PDF files can be used for assignment generation"
            )
        
        pdf_path = _resolve_upload_path(upload.location)
        if not pdf_path:
            raise HTTPException(
                status_code=404,
                detail=f"PDF file not found at {upload.location}"
            )
        
        print(f"[API] Generating assignment from PDF: {pdf_path}")
        
        # Generate assignment using AI
        def _generate():
            generator = AssignmentGenerator()
            generator.load_pdf(str(pdf_path), upload_id=request.course_upload_id)
            return generator.generate_assignment(
                num_questions=request.num_questions,
                course_name=course.name,
                difficulty=request.difficulty,
                question_type=request.question_type,
                emphasize=request.emphasize,
                topic=request.topic,
            )

        result = await run_in_threadpool(_generate)
        
        print(f"[API] Generated {len(result['questions'])} questions")
        
        # Create temporary directory for DOCX files
        temp_dir = Path(tempfile.mkdtemp())
        assignment_docx_path = temp_dir / f"assignment_{request.assignment_name.replace(' ', '_')}.docx"
        solution_docx_path = temp_dir / f"solution_{request.assignment_name.replace(' ', '_')}.docx"
        
        # Generate assignment DOCX
        deadline_str = request.deadline.strftime("%B %d, %Y at %I:%M %p")
        create_assignment_docx(
            questions=result['questions'],
            course_name=course.name,
            instructor_name=f"{course.instructor.first_name} {course.instructor.last_name}",
            course_id=str(course.id),
            total_marks=request.max_marks,
            output_path=str(assignment_docx_path),
            assignment_name=request.assignment_name or "Assignment",
            deadline=deadline_str
        )
        print(f"[API] Created assignment DOCX: {assignment_docx_path}")
        
        # Generate solution DOCX
        # Use actual AI-generated solutions
        solutions = result['solutions']  # AI now generates real solutions
        
        create_solution_docx(
            questions=result['questions'],
            solutions=solutions,
            course_name=course.name,
            instructor_name=f"{course.instructor.first_name} {course.instructor.last_name}",
            course_id=str(course.id),
            total_marks=request.max_marks,
            output_path=str(solution_docx_path),
            assignment_name=request.assignment_name or "Assignment",
            deadline=deadline_str
        )
        print(f"[API] Created solution DOCX: {solution_docx_path}")
        
        # Upload assignment DOCX as course material through the storage provider
        # (Supabase Storage in production; local fs in dev).
        assignment_upload = CourseUploadCreate(
            course_id=course.id,
            name=f"{request.assignment_name or 'Assignment'}.docx",
            is_course_material=True
        )

        # Create upload record in database first to get the ID
        new_upload = CourseUploadModel(
            course_id=assignment_upload.course_id,
            uploader_id=current_user.id,
            upload_time=datetime.now(timezone.utc),
            access_role=UserRole.FACULTY,  # hidden from students until the assignment is published
            name=assignment_upload.name,
            location="",  # Will be updated after file is uploaded
            is_course_material=assignment_upload.is_course_material,
            material_date=assignment_upload.material_date,
        )
        db.add(new_upload)
        db.commit()
        db.refresh(new_upload)

        file_extension = ".docx"
        storage_key = tenant_key(new_upload.institution_id, f"course_uploads/{course.id}/{new_upload.id}{file_extension}")
        stored_key = get_storage().save_path(
            assignment_docx_path,
            storage_key,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

        new_upload.location = stored_key
        db.add(new_upload)
        db.commit()
        db.refresh(new_upload)
        
        print(f"[API] Uploaded assignment file with ID: {new_upload.id}")
        
        # Create the assignment record linked to the DOCX file
        assignment_create = AssignmentCreate(
            course_id=course.id,
            title=request.assignment_name or "Assignment",
            description=request.assignment_description,
            deadline=request.deadline,
            total_marks=Decimal(str(request.max_marks)),
            assignment_file_id=new_upload.id,  # Link to the DOCX file
            requires_handwriting=request.requires_handwriting,  # Handwriting requirement
            status="draft",  # teacher reviews and publishes before students can see it
        )
        
        created_assignment = assignment_functions.create_assignment(
            db,
            assignment_create,
            current_user.id
        )
        
        print(f"[API] Assignment saved to database with ID: {created_assignment.id}")
        
        # Read solution file and encode as base64 for frontend download
        with open(solution_docx_path, 'rb') as f:
            solution_file_content = f.read()
        solution_base64 = base64.b64encode(solution_file_content).decode('utf-8')
        
        # Prepare response
        questions_response = [
            AssignmentQuestion(
                question_number=q['question_number'],
                question_text=q['question_text']
            )
            for q in result['questions']
        ]
        
        solution_file_name = f"{request.assignment_name or 'Assignment'}_Solution.docx"
        
        # Clean up temporary files
        try:
            if assignment_docx_path.exists():
                assignment_docx_path.unlink()
                print(f"[API] Deleted temporary assignment file: {assignment_docx_path}")
            if solution_docx_path.exists():
                solution_docx_path.unlink()
                print(f"[API] Deleted temporary solution file: {solution_docx_path}")
        except Exception as e:
            print(f"[API WARNING] Failed to delete temporary files: {str(e)}")
        
        from app.utils.audit import log_audit
        log_audit(
            user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
            action="GENERATE", resource_type="ASSIGNMENT", resource_id=created_assignment.id,
            resource_name=request.assignment_name, course_id=course.id,
            details={"num_questions": len(result["questions"]), "difficulty": request.difficulty, "source_upload_id": request.course_upload_id, "status": "draft"},
        )
        return AssignmentGenerationResponse(
            assignment_id=created_assignment.id,
            questions=questions_response,
            total_questions=len(result['questions']),
            total_marks=request.max_marks,
            file_path=stored_key,
            solution_file_name=solution_file_name,
            solution_file_base64=solution_base64,
            status="draft",
        )

    except HTTPException:
        raise
    except llm.LLMError as e:
        print(f"[API ERROR] Assignment generation: AI unavailable ({type(e).__name__})")
        raise llm.to_http_exception(e)
    except FileNotFoundError as e:
        print(f"[API ERROR] File not found: {str(e)}")
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        print(f"[API ERROR] Value error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        print(f"[API ERROR] Assignment generation failed: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail="Assignment generation failed. Please try again."
        )


@router.post("/generate-exam/", response_model=ExamGenerationResponse)
async def generate_exam(
    request: ExamGenerationRequest,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """Generate a downloadable exam paper without timeline/database persistence."""
    print(f"\n{'='*60}")
    print("[API] Exam Generation Request")
    print(f"{'='*60}")
    print(f"[API] User: {current_user.email} (Role: {current_user.role})")
    print(f"[API] Exam Name: {request.exam_name}")
    print(f"[API] Total Marks: {request.total_marks}")
    print(f"[API] Difficulty: {request.difficulty}")
    print(f"[API] Include MCQ: {request.include_mcq} ({request.num_mcq_questions})")
    print(f"[API] Include Scenario: {request.include_scenario_written} ({request.num_scenario_questions})")
    print(f"[API] Include Conceptual: {request.include_conceptual_written} ({request.num_conceptual_questions})")
    print(f"[API] Additional Instructions: {request.additional_instructions}")
    print(f"[API] Emphasize: {request.emphasize}")
    print(f"[API] Selected PDF IDs: {request.course_upload_ids}")
    print(f"{'='*60}\n")

    if current_user.role != UserRole.FACULTY:
        raise HTTPException(status_code=403, detail="Only faculty members can generate exams")
    enforce_ai_access(db, current_user, "generate")

    if not (request.include_mcq or request.include_scenario_written or request.include_conceptual_written):
        raise HTTPException(status_code=400, detail="Select at least one exam section to generate")

    uploads = []
    upload_ids_and_paths: list[tuple] = []
    course = None

    from app.api.functions import course as course_functions
    for upload_id in request.course_upload_ids:
        upload = await upload_functions.get_course_upload_by_id(db, upload_id)
        if not upload:
            raise HTTPException(status_code=404, detail=f"Course material not found: {upload_id}")
        if not upload.name.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail=f"Material {upload_id} is not a PDF")
        path = _resolve_upload_path(upload.location)
        if not path:
            raise HTTPException(status_code=404, detail=f"PDF file not found at {upload.location}")

        if course is None:
            course = await course_functions.get_course_with_instructor(db, upload.course_id)
            if not course:
                raise HTTPException(status_code=404, detail="Course not found")
            if course.instructor_id != current_user.id:
                raise HTTPException(status_code=403, detail="You can only generate exams for your own courses")
        elif upload.course_id != course.id:
            raise HTTPException(status_code=400, detail="All selected PDFs must belong to the same course")

        uploads.append(upload)
        upload_ids_and_paths.append((upload_id, str(path), upload.name))
        print(f"[API] Using PDF source: {upload.name} ({path})")

    temp_dir = Path(tempfile.mkdtemp(prefix="exam_gen_"))
    safe_exam_name = _safe_name(request.exam_name)
    exam_docx_path = temp_dir / f"{safe_exam_name}_{uuid4().hex[:8]}.docx"
    marking_docx_path = temp_dir / f"{safe_exam_name}_MarkingKey_{uuid4().hex[:8]}.docx"

    try:
        print("[API] Generating exam content with AI...")
        generated = await run_in_threadpool(_generate_exam_from_pdfs, upload_ids_and_paths, request, course.name)
        parsed = generated["parsed"]
        marking_parts = _split_marking_key(parsed.get("marking_key_text", ""))
        print(
            f"[API] Generated sections: MCQ={len(parsed['mcq_questions'])}, "
            f"Scenario={len(parsed['scenario_questions'])}, Conceptual={len(parsed['conceptual_questions'])}"
        )

        create_exam_docx(
            exam_name=request.exam_name,
            exam_description=request.exam_description,
            course_name=course.name,
            instructor_name=f"{course.instructor.first_name} {course.instructor.last_name}",
            course_id=str(course.id),
            total_marks=request.total_marks,
            duration_minutes=request.duration_minutes,
            additional_instructions=request.additional_instructions,
            mcq_questions=parsed["mcq_questions"],
            scenario_questions=parsed["scenario_questions"],
            conceptual_questions=parsed["conceptual_questions"],
            output_path=str(exam_docx_path),
        )

        with open(exam_docx_path, "rb") as file_handle:
            exam_file_base64 = base64.b64encode(file_handle.read()).decode("utf-8")

        marking_file_name = None
        marking_file_base64 = None
        if request.include_marking_key:
            create_exam_marking_key_docx(
                exam_name=request.exam_name,
                course_name=course.name,
                instructor_name=f"{course.instructor.first_name} {course.instructor.last_name}",
                course_id=str(course.id),
                total_marks=request.total_marks,
                mcq_questions=parsed["mcq_questions"],
                scenario_questions=parsed["scenario_questions"],
                conceptual_questions=parsed["conceptual_questions"],
                mcq_key_text=marking_parts.get("mcq", ""),
                scenario_key_text=marking_parts.get("scenario", ""),
                conceptual_key_text=marking_parts.get("conceptual", ""),
                output_path=str(marking_docx_path),
            )
            with open(marking_docx_path, "rb") as file_handle:
                marking_file_base64 = base64.b64encode(file_handle.read()).decode("utf-8")
            marking_file_name = f"{safe_exam_name}_MarkingKey.docx"
            print(f"[API] Marking key generated: {marking_file_name}")

        print("[API] Exam generation completed successfully.")

        return ExamGenerationResponse(
            exam_name=request.exam_name,
            total_marks=request.total_marks,
            file_name=f"{safe_exam_name}.docx",
            file_base64=exam_file_base64,
            marking_key_file_name=marking_file_name,
            marking_key_file_base64=marking_file_base64,
            sections={
                "mcq_questions": parsed["mcq_questions"],
                "scenario_questions": parsed["scenario_questions"],
                "conceptual_questions": parsed["conceptual_questions"],
            },
            raw_text=generated["raw_text"],
        )
    except ValueError as error:
        print(f"[API ERROR] Exam generation value error: {str(error)}")
        raise HTTPException(status_code=400, detail=str(error))
    except HTTPException:
        raise
    except llm.LLMError as error:
        print(f"[API ERROR] Exam generation: AI unavailable ({type(error).__name__})")
        raise llm.to_http_exception(error)
    except Exception as error:
        print(f"[API ERROR] Exam generation failed: {str(error)}")
        raise HTTPException(status_code=500, detail="Exam generation failed. Please try again.")
    finally:
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception:
            pass


class PracticeQuizRequest(BaseModel):
    course_id: int
    num_questions: int = Field(5, ge=1, le=10, description="Number of questions (1-10)")
    topic: Optional[str] = Field(None, max_length=200, description="Optional topic to focus on")


class PracticeOption(BaseModel):
    label: str
    text: str


class PracticeQuestion(BaseModel):
    question_text: str
    options: list[PracticeOption]
    correct_label: str
    explanation: str
    source: Optional[dict] = None  # {file_name, page}


class PracticeQuizResponse(BaseModel):
    course_id: int
    topic: str
    questions: list[PracticeQuestion]
    sources: list[dict]  # [{ref, upload_id, file_name, page, snippet}]


@router.post("/practice-quiz/", response_model=PracticeQuizResponse)
async def generate_practice_quiz_endpoint(
    request: PracticeQuizRequest,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """
    Generate an ungraded AI practice quiz grounded only in the course's own material.

    Students must be enrolled in the course (teachers of the course and admins can preview).
    Nothing is saved: the answers and explanations come back with the questions.
    """
    from app.api.functions import course as course_functions
    from app.core.visibility import can_manage_course
    from app.utils.practice_quiz import NoCourseMaterial, generate_practice_quiz

    course = await course_functions.get_course_by_id(db, request.course_id)
    if current_user.role == UserRole.STUDENT:
        if not course_functions.is_enrolled(db, current_user.id, course.id):
            raise HTTPException(status_code=403, detail="You are not enrolled in this course")
    elif not can_manage_course(current_user, course):
        raise HTTPException(status_code=403, detail="Access denied")
    enforce_ai_access(db, current_user, "practice")

    uploads = upload_functions.get_course_pdf_uploads(db, course.id)
    try:
        result = await run_in_threadpool(
            generate_practice_quiz, uploads, course.name, request.num_questions, request.topic
        )
    except NoCourseMaterial as e:
        raise HTTPException(status_code=422, detail=str(e))
    except llm.LLMError as e:
        raise llm.to_http_exception(e)

    from app.utils.audit import log_audit
    log_audit(
        user_id=current_user.id, user_email=current_user.email, user_role=str(current_user.role),
        action="GENERATE", resource_type="PRACTICE_QUIZ", resource_id=None,
        resource_name=course.name, course_id=course.id,
        details={"num_questions": len(result["questions"]), "topic": result["topic"][:100]},
    )
    return PracticeQuizResponse(course_id=course.id, **result)


@router.get("/check-pdf-materials/{course_id}/")
async def check_pdf_materials(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    """
    Check if a course has any PDF materials available for quiz generation
    Returns list of PDF course materials
    """
    # Verify user access
    if current_user.role not in [UserRole.FACULTY, UserRole.ADMIN]:
        raise HTTPException(
            status_code=403,
            detail="Access denied"
        )
    
    # For faculty, verify they own the course
    if current_user.role == UserRole.FACULTY:
        from app.api.functions import course as course_functions
        try:
            course = await course_functions.get_course_by_id(db, course_id)
            if course.instructor_id != current_user.id:
                raise HTTPException(
                    status_code=403,
                    detail="You can only access your own courses"
                )
        except Exception as e:
            raise HTTPException(
                status_code=404,
                detail=f"Course not found: {str(e)}"
            )
    
    # Get all course materials
    try:
        materials = upload_functions.get_course_materials(
            db,
            course_id,
            skip=0,
            limit=100,
        )

        # Filter for PDF files only
        pdf_materials = [
            {
                "id": material.id,
                "name": material.name,
                "uploaded_at": material.upload_time.isoformat() if material.upload_time else None,
                "material_date": material.material_date.isoformat() if material.material_date else None
            }
            for material in materials
            if material.name.lower().endswith('.pdf')
        ]
        
        return {
            "course_id": course_id,
            "total_pdf_materials": len(pdf_materials),
            "pdf_materials": pdf_materials
        }
    
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch course materials: {str(e)}"
        )
