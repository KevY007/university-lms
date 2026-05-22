"""
AI Assignment Generator using Groq and LangChain
Generates assignments from PDF documents
"""
import os
import re
from pathlib import Path
from typing import List, Dict, Any
from langchain_groq import ChatGroq
from dotenv import load_dotenv

load_dotenv()


class AssignmentGenerator:
    """Generate assignments from PDF documents using AI"""

    def __init__(self):
        """Initialize the assignment generator with LLM (embeddings shared via embedding_store)"""
        print("[AI Assignment Generator] Initializing...")
        self.groq_api_key = os.environ.get("GROQ_API_KEY")
        if not self.groq_api_key:
            print("[AI Assignment Generator] ERROR: GROQ_API_KEY not found")
            raise ValueError("GROQ_API_KEY not found in environment variables")

        print("[AI Assignment Generator] Initializing Groq LLM...")
        self.llm = ChatGroq(
            model="llama-3.3-70b-versatile",
            api_key=self.groq_api_key
        )
        print("[AI Assignment Generator] LLM initialized")

        self.retriever = None
        print("[AI Assignment Generator] Initialization complete")

    def load_pdf(self, pdf_path: str, upload_id: int = None) -> None:
        """
        Load PDF via persistent embedding store (or in-memory fallback).

        Args:
            pdf_path: Path to the PDF file.
            upload_id: CourseUpload DB id — used to look up / save persistent embeddings.
                       If None, always builds in-memory.
        """
        from app.utils.embedding_store import load_retriever_or_build, _build_in_memory

        print(f"[AI Assignment Generator] Loading PDF: {pdf_path} (upload_id={upload_id})")
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        if upload_id is not None:
            self.retriever = load_retriever_or_build(upload_id, pdf_path, k=6)
        else:
            self.retriever = _build_in_memory(pdf_path, k=6)

        if self.retriever is None:
            raise ValueError(f"Could not build retriever for {pdf_path}")
        print("[AI Assignment Generator] PDF ready (embeddings loaded)")
    
    def generate_assignment(
        self, 
        num_questions: int = 5,
        course_name: str = "the course",
        difficulty: str = "Medium",
        question_type: str = "Theoretical Based",
        emphasize: str = None,
        topic: str = "the document"
    ) -> Dict[str, Any]:
        """
        Generate an assignment from the loaded PDF
        
        Args:
            num_questions: Number of questions to generate (default: 5)
            course_name: Name of the course for context
            difficulty: Difficulty level - "Easy", "Medium", or "Hard" (default: "Medium")
            question_type: Question type - "Scenario Based" or "Theoretical Based" (default: "Theoretical Based")
            emphasize: Optional emphasis/focus areas
            topic: Topic description for better context (default: "the document")
        
        Returns:
            Dictionary containing questions list
        """
        print(f"[AI Assignment Generator] Starting assignment generation: {num_questions} questions, difficulty: {difficulty}, type: {question_type}, course: {course_name}")
        if not self.retriever:
            print("[AI Assignment Generator] ERROR: No PDF loaded")
            raise ValueError("No PDF loaded. Call load_pdf() first.")
        
        # Retrieve relevant documents
        print("[AI Assignment Generator] Retrieving relevant content from PDF...")
        docs = self.retriever.invoke(topic)
        context = "\n\n".join([doc.page_content for doc in docs])
        print(f"[AI Assignment Generator] Retrieved {len(docs)} relevant chunks ({len(context)} characters)")
        
        # Adjust difficulty instructions
        difficulty_instructions = {
            "Easy": "straightforward questions that test basic understanding and recall",
            "Medium": "moderately challenging questions that require understanding and application of concepts",
            "Hard": "challenging questions that require deep understanding, critical thinking, and analysis"
        }
        difficulty_desc = difficulty_instructions.get(difficulty, difficulty_instructions["Medium"])
        
        # Adjust question type instructions
        question_type_instructions = {
            "Theoretical Based": "Focus on theoretical concepts, definitions, principles, and explanations of concepts from the material.",
            "Scenario Based": "Create realistic scenarios or case studies that require applying the concepts to practical situations. Provide context and ask students to analyze, solve problems, or make decisions based on the scenarios."
        }
        question_type_desc = question_type_instructions.get(question_type, question_type_instructions["Theoretical Based"])
        
        # Build emphasis section
        emphasis_instruction = ""
        if emphasize and emphasize.strip():
            emphasis_instruction = f"\n\nIMPORTANT: Pay special attention to and emphasize the following aspects:\n{emphasize}\n"
        
        # Create assignment generation prompt
        print("[AI Assignment Generator] Sending request to Groq AI (Llama 3.3 70B)...")
        assignment_prompt = f"""Course name this is being generated for is {course_name} so you can know the context behind it and that it's a course. Using only the following context from the document, generate {num_questions} assignment questions about {topic}.

Difficulty Level: {difficulty}
The questions should be {difficulty_desc}.

Question Type: {question_type}
{question_type_desc}{emphasis_instruction}

Each question should:
- Be numbered (1., 2., 3., etc.)
- Be clear, detailed, and specific
- Test understanding at {difficulty} difficulty level
- Follow the {question_type} approach
- Require thoughtful written responses (not multiple choice)
- Include sufficient detail so students understand what is being asked
- Be followed by a detailed solution/answer

Format each question and solution exactly like this:
1. Question text here?
Solution: Detailed answer to the question here.

2. Next question text here?
Solution: Detailed answer to the next question here.

Context: {context}

Assignment Questions and Solutions:"""
        
        # Generate assignment using LLM
        print("[AI Assignment Generator] Waiting for AI response...")
        response = self.llm.invoke(assignment_prompt)
        assignment_text = response.content
        print(f"[AI Assignment Generator] AI response received ({len(assignment_text)} characters)")
        
        # Parse the generated assignment into structured format
        print("[AI Assignment Generator] Parsing assignment text into structured format...")
        questions, solutions = self._parse_assignment_text(assignment_text)
        print(f"[AI Assignment Generator] Successfully parsed {len(questions)} questions and {len(solutions)} solutions")
        
        print("[AI Assignment Generator] Assignment generation complete!")
        return {
            "questions": questions,
            "solutions": solutions,
            "total_questions": len(questions),
            "raw_text": assignment_text
        }
    
    def _parse_assignment_text(self, assignment_text: str) -> tuple[List[Dict[str, Any]], List[str]]:
        """
        Parse the LLM-generated assignment text into structured question objects and solutions
        
        Args:
            assignment_text: Raw assignment text from LLM
        
        Returns:
            Tuple of (questions list, solutions list)
        """
        print("[AI Assignment Generator] Starting assignment text parsing...")
        questions = []
        solutions = []
        
        # Split into individual questions using regex
        # Look for pattern: number followed by period and question text
        question_blocks = re.split(r'\n(?=\d+\.)', assignment_text.strip())
        print(f"[AI Assignment Generator] Found {len(question_blocks)} question blocks")
        
        for idx, block in enumerate(question_blocks, 1):
            if not block.strip():
                continue
            
            # Extract question number, text, and solution
            # Pattern: "1. Question text?\nSolution: Solution text"
            question_match = re.match(r'(\d+)\.\s*(.+?)(?:\n|^)Solution:\s*(.+)', block, re.DOTALL | re.IGNORECASE)
            if not question_match:
                # Try without solution (fallback)
                question_match = re.match(r'(\d+)\.\s*(.+)', block, re.DOTALL)
                if not question_match:
                    print(f"[AI Assignment Generator] Warning: Could not parse question block {idx}")
                    continue
                
                question_num = int(question_match.group(1))
                question_text = question_match.group(2).strip()
                solution_text = "Answer will be provided by instructor"
                print(f"[AI Assignment Generator] Warning: No solution found for question {question_num}")
            else:
                question_num = int(question_match.group(1))
                question_text = question_match.group(2).strip()
                solution_text = question_match.group(3).strip()
            
            # Only add if we have question text
            if question_text:
                questions.append({
                    "question_number": question_num,
                    "question_text": question_text
                })
                solutions.append(solution_text)
                print(f"[AI Assignment Generator] Successfully parsed question {question_num}")
            else:
                print(f"[AI Assignment Generator] Warning: Empty question {question_num}")
        
        print(f"[AI Assignment Generator] Parsing complete: {len(questions)} questions extracted")
        return questions, solutions
    
    def cleanup(self):
        """Release retriever reference (persistent store not deleted)."""
        self.retriever = None


def generate_assignment_from_pdf(
    pdf_path: str,
    num_questions: int = 5,
    course_name: str = "the course",
    difficulty: str = "Medium",
    emphasize: str = None,
    topic: str = "the document",
    upload_id: int = None,
) -> Dict[str, Any]:
    """Convenience wrapper. upload_id enables persistent embedding cache."""
    generator = AssignmentGenerator()
    try:
        generator.load_pdf(pdf_path, upload_id=upload_id)
        return generator.generate_assignment(num_questions, course_name, difficulty, emphasize, topic)
    finally:
        generator.cleanup()
