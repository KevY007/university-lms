"""
DOCX Generator for Assignments
Creates formatted DOCX files for assignments and solutions
"""
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from typing import List, Dict, Any
from pathlib import Path


def create_assignment_docx(
    questions: List[Dict[str, Any]],
    course_name: str,
    instructor_name: str,
    course_id: str,
    total_marks: float,
    output_path: str,
    assignment_name: str = "Assignment",
    deadline: str = None
) -> str:
    """
    Create a formatted assignment DOCX file
    
    Args:
        questions: List of question dictionaries with question_text
        course_name: Name of the course
        instructor_name: Name of the instructor
        course_id: Course ID
        total_marks: Total marks for the assignment
        output_path: Path where to save the DOCX file
        assignment_name: Name of the assignment (default: "Assignment")
        deadline: Deadline for the assignment (optional)
    
    Returns:
        Path to the created DOCX file
    """
    print(f"[DOCX Generator] Creating assignment document...")
    doc = Document()
    
    # Course Name (center, bold, large)
    course_heading = doc.add_paragraph()
    course_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    course_run = course_heading.add_run(course_name)
    course_run.bold = True
    course_run.font.size = Pt(20)
    
    # Assignment Name (center, bold, medium)
    assignment_heading = doc.add_paragraph()
    assignment_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    assignment_run = assignment_heading.add_run(assignment_name)
    assignment_run.bold = True
    assignment_run.font.size = Pt(16)
    
    # Instructor and Course ID (center, medium)
    info_heading = doc.add_paragraph()
    info_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    info_run = info_heading.add_run(f"Instructor: {instructor_name} - Course ID: {course_id}")
    info_run.font.size = Pt(12)
    
    # Add spacing
    doc.add_paragraph()
    
    # Total Marks and Deadline on same line (bold + dark blue)
    marks_para = doc.add_paragraph()
    marks_run_label = marks_para.add_run("Total Marks: ")
    marks_run_label.bold = True
    marks_run_label.font.color.rgb = RGBColor(0, 0, 139)  # Dark blue
    
    marks_run_value = marks_para.add_run(str(total_marks))
    marks_run_value.font.color.rgb = RGBColor(0, 0, 0)  # Reset to black
    
    if deadline:
        # Add tabs to push deadline to the right
        marks_para.add_run("\t\t\t")
        
        deadline_run_label = marks_para.add_run("Deadline: ")
        deadline_run_label.bold = True
        deadline_run_label.font.color.rgb = RGBColor(0, 0, 139)  # Dark blue
        
        deadline_run_value = marks_para.add_run(deadline)
        deadline_run_value.font.color.rgb = RGBColor(0, 0, 0)  # Reset to black
    
    # Add spacing
    doc.add_paragraph()
    
    # Questions
    for question in questions:
        question_para = doc.add_paragraph()
        
        # Question number (bold, medium)
        q_num_run = question_para.add_run(f"Question {question['question_number']}: ")
        q_num_run.bold = True
        q_num_run.font.size = Pt(12)
        
        # Question text (medium, normal)
        q_text_run = question_para.add_run(question['question_text'])
        q_text_run.font.size = Pt(12)
        
        # Add spacing between questions
        doc.add_paragraph()
    
    # Save document
    doc.save(output_path)
    print(f"[DOCX Generator] Assignment document saved to: {output_path}")
    return output_path


def create_solution_docx(
    questions: List[Dict[str, Any]],
    solutions: List[str],
    course_name: str,
    instructor_name: str,
    course_id: str,
    total_marks: float,
    output_path: str,
    assignment_name: str = "Assignment",
    deadline: str = None
) -> str:
    """
    Create a formatted solution DOCX file
    
    Args:
        questions: List of question dictionaries
        solutions: List of AI-generated solution texts
        course_name: Name of the course
        instructor_name: Name of the instructor
        course_id: Course ID
        total_marks: Total marks for the assignment
        output_path: Path where to save the DOCX file
        assignment_name: Name of the assignment (default: "Assignment")
        deadline: Deadline for the assignment (optional)
    
    Returns:
        Path to the created DOCX file
    """
    print(f"[DOCX Generator] Creating solution document...")
    doc = Document()
    
    # Course Name (center, bold, large)
    course_heading = doc.add_paragraph()
    course_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    course_run = course_heading.add_run(course_name)
    course_run.bold = True
    course_run.font.size = Pt(20)
    
    # Assignment Name with SOLUTION KEY (center, bold, medium, green)
    assignment_heading = doc.add_paragraph()
    assignment_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    assignment_run = assignment_heading.add_run(f"{assignment_name} - SOLUTION KEY")
    assignment_run.bold = True
    assignment_run.font.size = Pt(16)
    assignment_run.font.color.rgb = RGBColor(0, 128, 0)  # Green
    
    # Instructor and Course ID (center, medium)
    info_heading = doc.add_paragraph()
    info_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    info_run = info_heading.add_run(f"Instructor: {instructor_name} - Course ID: {course_id}")
    info_run.font.size = Pt(12)
    
    # Add spacing
    doc.add_paragraph()
    
    # Total Marks and Deadline on same line
    marks_para = doc.add_paragraph()
    marks_run_label = marks_para.add_run("Total Marks: ")
    marks_run_label.bold = True
    marks_run_label.font.color.rgb = RGBColor(0, 0, 139)  # Dark blue
    
    marks_run_value = marks_para.add_run(str(total_marks))
    marks_run_value.font.color.rgb = RGBColor(0, 0, 0)  # Reset to black
    
    if deadline:
        # Add tabs to push deadline to the right
        marks_para.add_run("\t\t\t")
        
        deadline_run_label = marks_para.add_run("Deadline: ")
        deadline_run_label.bold = True
        deadline_run_label.font.color.rgb = RGBColor(0, 0, 139)  # Dark blue
        
        deadline_run_value = marks_para.add_run(deadline)
        deadline_run_value.font.color.rgb = RGBColor(0, 0, 0)  # Reset to black
    
    # Add spacing
    doc.add_paragraph()
    
    # Questions and Solutions
    for idx, (question, solution) in enumerate(zip(questions, solutions)):
        # Question
        question_para = doc.add_paragraph()
        q_num_run = question_para.add_run(f"Question {question['question_number']}: ")
        q_num_run.bold = True
        q_num_run.font.size = Pt(12)
        
        q_text_run = question_para.add_run(question['question_text'])
        q_text_run.font.size = Pt(12)
        
        # Add one line gap before solution
        doc.add_paragraph()
        
        # Solution
        solution_para = doc.add_paragraph()
        sol_label_run = solution_para.add_run("Solution: ")
        sol_label_run.bold = True
        sol_label_run.font.color.rgb = RGBColor(0, 128, 0)  # Green
        sol_label_run.font.size = Pt(11)
        
        sol_text_run = solution_para.add_run(solution)
        sol_text_run.font.size = Pt(11)
        sol_text_run.font.color.rgb = RGBColor(64, 64, 64)  # Dark gray
        
        # Add spacing between questions
        doc.add_paragraph()
    
    # Save document
    doc.save(output_path)
    print(f"[DOCX Generator] Solution document saved to: {output_path}")
    return output_path


def create_exam_docx(
    exam_name: str,
    exam_description: str,
    course_name: str,
    instructor_name: str,
    course_id: str,
    total_marks: float,
    duration_minutes: int,
    additional_instructions: str,
    mcq_questions: List[Dict[str, Any]],
    scenario_questions: List[Dict[str, Any]],
    conceptual_questions: List[Dict[str, Any]],
    output_path: str,
) -> str:
    """Create a professional exam paper DOCX."""
    doc = Document()

    heading = doc.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading_run = heading.add_run(course_name)
    heading_run.bold = True
    heading_run.font.size = Pt(20)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title.add_run(exam_name or "Exam")
    title_run.bold = True
    title_run.font.size = Pt(16)

    info = doc.add_paragraph()
    info.alignment = WD_ALIGN_PARAGRAPH.CENTER
    info.add_run(f"Instructor: {instructor_name} | Course ID: {course_id}")
    doc.add_paragraph()

    meta = doc.add_paragraph()
    marks_run = meta.add_run(f"Total Marks: {total_marks}")
    marks_run.bold = True
    marks_run.font.color.rgb = RGBColor(0, 0, 139)
    if duration_minutes:
        meta.add_run("    ")
        duration_run = meta.add_run(f"Duration: {duration_minutes} minutes")
        duration_run.bold = True
        duration_run.font.color.rgb = RGBColor(0, 0, 139)

    if exam_description:
        desc = doc.add_paragraph()
        desc_run = desc.add_run(f"Description: {exam_description}")
        desc_run.italic = True

    if additional_instructions:
        instructions_title = doc.add_paragraph()
        instructions_title.add_run("General Instructions").bold = True
        instructions = doc.add_paragraph(additional_instructions)
        instructions.style = doc.styles["List Bullet"]

    part_number = 1

    if mcq_questions:
        section = doc.add_paragraph()
        section_run = section.add_run(f"Part {chr(64 + part_number)} - Multiple Choice Questions")
        section_run.bold = True
        section_run.font.size = Pt(13)
        for question in mcq_questions:
            q_paragraph = doc.add_paragraph()
            q_paragraph.add_run(
                f"{question.get('question_number', '')}. {question.get('question_text', '')} ({question.get('marks', 0)} marks)"
            ).bold = True
            options = question.get("options", {})
            for option_key in ["A", "B", "C", "D"]:
                if option_key in options:
                    doc.add_paragraph(f"{option_key}) {options[option_key]}")
        part_number += 1
        doc.add_paragraph()

    if scenario_questions:
        section = doc.add_paragraph()
        section_run = section.add_run(f"Part {chr(64 + part_number)} - Scenario-Based Questions")
        section_run.bold = True
        section_run.font.size = Pt(13)
        for question in scenario_questions:
            prompt = f"{question.get('question_number', '')}. {question.get('question_text', '')} ({question.get('marks', 0)} marks)"
            doc.add_paragraph(prompt)
        part_number += 1
        doc.add_paragraph()

    if conceptual_questions:
        section = doc.add_paragraph()
        section_run = section.add_run(f"Part {chr(64 + part_number)} - Conceptual/Theoretical Questions")
        section_run.bold = True
        section_run.font.size = Pt(13)
        for question in conceptual_questions:
            prompt = f"{question.get('question_number', '')}. {question.get('question_text', '')} ({question.get('marks', 0)} marks)"
            doc.add_paragraph(prompt)

    doc.save(output_path)
    return output_path


def create_exam_marking_key_docx(
    exam_name: str,
    course_name: str,
    instructor_name: str,
    course_id: str,
    total_marks: float,
    mcq_questions: List[Dict[str, Any]],
    scenario_questions: List[Dict[str, Any]],
    conceptual_questions: List[Dict[str, Any]],
    mcq_key_text: str,
    scenario_key_text: str,
    conceptual_key_text: str,
    output_path: str,
) -> str:
    """Create exam marking key DOCX."""
    doc = Document()
    heading = doc.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = heading.add_run(f"{exam_name} - MARKING KEY")
    run.bold = True
    run.font.size = Pt(16)
    run.font.color.rgb = RGBColor(0, 128, 0)

    info = doc.add_paragraph()
    info.alignment = WD_ALIGN_PARAGRAPH.CENTER
    info.add_run(f"{course_name} | Instructor: {instructor_name} | Course ID: {course_id}")
    doc.add_paragraph(f"Total Marks: {total_marks}")
    doc.add_paragraph()

    if mcq_questions:
        doc.add_paragraph("MCQ Answer Key").runs[0].bold = True
        for question in mcq_questions:
            answer = question.get("correct_answer", "")
            text = question.get("question_text", "")
            doc.add_paragraph(f"Q{question.get('question_number')}: {answer} - {text}")
        if mcq_key_text:
            doc.add_paragraph(mcq_key_text)
        doc.add_paragraph()

    if scenario_questions:
        doc.add_paragraph("Scenario-Based Suggested Marking Points").runs[0].bold = True
        if scenario_key_text:
            doc.add_paragraph(scenario_key_text)
        else:
            for question in scenario_questions:
                doc.add_paragraph(f"Q{question.get('question_number')}: evaluate analytical clarity and application.")
        doc.add_paragraph()

    if conceptual_questions:
        doc.add_paragraph("Conceptual/Theoretical Suggested Marking Points").runs[0].bold = True
        if conceptual_key_text:
            doc.add_paragraph(conceptual_key_text)
        else:
            for question in conceptual_questions:
                doc.add_paragraph(f"Q{question.get('question_number')}: evaluate conceptual correctness and depth.")

    doc.save(output_path)
    return output_path
