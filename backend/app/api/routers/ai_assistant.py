"""
AI Assistant API Router
Provides endpoints for AI-powered quiz and assignment generation
"""
from fastapi import APIRouter, Depends, HTTPException, File, UploadFile
from sqlalchemy.orm import Session
from typing import Annotated, Optional
from pydantic import BaseModel, Field
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal
import tempfile
import os
import base64

from app.core.dependencies import get_db
from app.core.rolechecker import RoleChecker
from app.core.settings import config
from app.models.user import UserRole
from app.models.course_upload import CourseUpload as CourseUploadModel
from app.api.functions import auth as auth_functions
from app.api.functions import course_upload as upload_functions
from app.api.functions import quiz as quiz_functions
from app.api.functions import assignment as assignment_functions
from app.utils.ai_quiz_generator import generate_quiz_from_pdf
from app.utils.ai_assignment_generator import AssignmentGenerator
from app.utils.docx_generator import create_assignment_docx, create_solution_docx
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


class AssignmentGenerationRequest(BaseModel):
    """Request model for assignment generation"""
    course_upload_id: int = Field(..., description="ID of the PDF course material")
    num_questions: int = Field(5, ge=1, le=50, description="Number of questions (1-50)")
    max_marks: int = Field(..., ge=1, description="Maximum marks for the assignment")
    assignment_name: Optional[str] = Field("Assignment", description="Name of the assignment")
    assignment_description: Optional[str] = Field(None, description="Description of the assignment")
    difficulty: Optional[str] = Field("Medium", description="Difficulty level: Easy, Medium, or Hard")
    emphasize: Optional[str] = Field(None, description="Optional emphasis/focus areas for AI")
    deadline: datetime = Field(..., description="Assignment deadline")
    topic: Optional[str] = Field("the course material", description="Topic for assignment generation")
    requires_handwriting: bool = Field(False, description="Whether assignment requires handwritten submission")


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
    
    # Get the course upload (PDF file)
    try:
        upload = await upload_functions.get_course_upload_with_details(
            db, 
            request.course_upload_id
        )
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
    
    # Verify file exists
    pdf_path = Path(upload.location)
    if not pdf_path.exists():
        raise HTTPException(
            status_code=404,
            detail="PDF file not found on server"
        )
    
    # Verify faculty owns the course
    from app.api.functions import course as course_functions
    try:
        course = await course_functions.get_course_by_id(db, upload.course_id)
        if course.instructor_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="You can only generate quizzes for your own courses"
            )
    except Exception as e:
        raise HTTPException(
            status_code=404,
            detail=f"Course not found: {str(e)}"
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
        
        result = generate_quiz_from_pdf(
            pdf_path=str(pdf_path),
            num_questions=request.num_questions,
            max_marks=request.max_marks,
            course_name=course.name,
            difficulty=request.difficulty,
            emphasize=request.emphasize,
            topic=request.topic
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
            questions=quiz_questions
        )
        
        created_quiz = quiz_functions.create_quiz(db, quiz_create, current_user.id)
        print(f"[API] Quiz saved to database with ID: {created_quiz.id}")
        
        return QuizGenerationResponse(**result)
    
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
            detail=f"Quiz generation failed: {str(e)}"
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
        print(f"[API] Requires Handwriting: {request.requires_handwriting}")
        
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
        
        pdf_path = Path(upload.location)
        if not pdf_path.exists():
            raise HTTPException(
                status_code=404,
                detail=f"PDF file not found at {upload.location}"
            )
        
        print(f"[API] Generating assignment from PDF: {pdf_path}")
        
        # Generate assignment using AI
        generator = AssignmentGenerator()
        generator.load_pdf(str(pdf_path))
        
        result = generator.generate_assignment(
            num_questions=request.num_questions,
            course_name=course.name,
            difficulty=request.difficulty,
            emphasize=request.emphasize,
            topic=request.topic
        )
        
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
        
        # Upload assignment DOCX as course material
        with open(assignment_docx_path, 'rb') as f:
            assignment_file_content = f.read()
        
        # Save the DOCX file to the data directory structure using config
        backend_dir = Path(__file__).parent.parent.parent.parent
        upload_dir = backend_dir / config.get_course_upload_dir / str(course.id)
        upload_dir.mkdir(parents=True, exist_ok=True)
        
        # Create the upload record first to get the ID
        assignment_upload = CourseUploadCreate(
            course_id=course.id,
            name=f"{request.assignment_name or 'Assignment'}.docx",
            is_course_material=True
        )
        
        # Create upload record in database (without file location yet)
        new_upload = CourseUploadModel(
            course_id=assignment_upload.course_id,
            uploader_id=current_user.id,
            upload_time=datetime.now(timezone.utc),
            access_role=assignment_upload.access_role,
            name=assignment_upload.name,
            location="",  # Will be updated after file is saved
            is_course_material=assignment_upload.is_course_material,
            material_date=assignment_upload.material_date,
        )
        db.add(new_upload)
        db.commit()
        db.refresh(new_upload)
        
        # Now save the file using the upload ID
        file_extension = ".docx"
        final_assignment_path = upload_dir / f"{new_upload.id}{file_extension}"
        with open(final_assignment_path, 'wb') as f:
            f.write(assignment_file_content)
        
        # Update the location in the database (relative path from backend directory)
        new_upload.location = str(final_assignment_path.relative_to(backend_dir))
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
            max_marks=Decimal(str(request.max_marks)),
            assignment_file_id=new_upload.id,  # Link to the DOCX file
            requires_handwriting=request.requires_handwriting  # Handwriting requirement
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
        
        return AssignmentGenerationResponse(
            assignment_id=created_assignment.id,
            questions=questions_response,
            total_questions=len(result['questions']),
            total_marks=request.max_marks,
            file_path=str(final_assignment_path),
            solution_file_name=solution_file_name,
            solution_file_base64=solution_base64
        )
    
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
            detail=f"Assignment generation failed: {str(e)}"
        )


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
        materials = await upload_functions.get_course_uploads_by_course(
            db, 
            course_id,
            page=1,
            size=100
        )
        
        # Filter for PDF files only
        pdf_materials = [
            {
                "id": material.id,
                "name": material.name,
                "uploaded_at": material.uploaded_at.isoformat() if material.uploaded_at else None,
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
