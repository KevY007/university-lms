"""
AI Quiz Generator using Groq and LangChain
Generates multiple-choice quizzes from PDF documents
"""
import os
import re
from pathlib import Path
from typing import List, Dict, Any
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma
from langchain_groq import ChatGroq
from dotenv import load_dotenv

load_dotenv()


class QuizGenerator:
    """Generate multiple-choice quizzes from PDF documents using AI"""
    
    def __init__(self):
        """Initialize the quiz generator with embeddings and LLM"""
        print("[AI Quiz Generator] Initializing...")
        # Check for Groq API key
        self.groq_api_key = os.environ.get("GROQ_API_KEY")
        if not self.groq_api_key:
            print("[AI Quiz Generator] ERROR: GROQ_API_KEY not found")
            raise ValueError("GROQ_API_KEY not found in environment variables")
        
        print("[AI Quiz Generator] Loading HuggingFace embeddings model...")
        # Initialize embeddings model
        self.embeddings = HuggingFaceEmbeddings(
            model_name="sentence-transformers/all-mpnet-base-v2"
        )
        print("[AI Quiz Generator] Embeddings model loaded")
        
        print("[AI Quiz Generator] Initializing Groq LLM...")
        # Initialize LLM
        self.llm = ChatGroq(
            model="llama-3.3-70b-versatile",
            api_key=self.groq_api_key
        )
        print("[AI Quiz Generator] LLM initialized")
        
        self.vectorstore = None
        self.retriever = None
        print("[AI Quiz Generator] Initialization complete")
    
    def load_pdf(self, pdf_path: str) -> None:
        """
        Load and process a PDF file into the vector database
        
        Args:
            pdf_path: Path to the PDF file
        """
        print(f"[AI Quiz Generator] Loading PDF: {pdf_path}")
        if not os.path.exists(pdf_path):
            print(f"[AI Quiz Generator] ERROR: PDF file not found: {pdf_path}")
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")
        
        # Load PDF
        print("[AI Quiz Generator] Parsing PDF document...")
        loader = PyPDFLoader(pdf_path)
        documents = loader.load()
        print(f"[AI Quiz Generator] Loaded {len(documents)} pages from PDF")
        
        # Split documents into chunks
        print("[AI Quiz Generator] Splitting document into chunks...")
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000, 
            chunk_overlap=200
        )
        splits = text_splitter.split_documents(documents)
        print(f"[AI Quiz Generator] Created {len(splits)} text chunks")
        
        # Create vector store from documents (in-memory to avoid file watching issues)
        print("[AI Quiz Generator] Creating vector embeddings (this may take a moment)...")
        self.vectorstore = Chroma.from_documents(
            documents=splits,
            embedding=self.embeddings,
            persist_directory=None  # Use in-memory storage to avoid file watcher triggers
        )
        print("[AI Quiz Generator] Vector store created")
        
        # Create retriever
        self.retriever = self.vectorstore.as_retriever(
            search_kwargs={"k": 6}  # Retrieve top 6 relevant chunks
        )
        print("[AI Quiz Generator] PDF processing complete")
    
    def generate_quiz(
        self, 
        num_questions: int = 5,
        max_marks: int = None,
        course_name: str = "the course",
        difficulty: str = "Medium",
        question_type: str = "Theoretical Based",
        emphasize: str = None,
        topic: str = "the document"
    ) -> Dict[str, Any]:
        """
        Generate a multiple-choice quiz from the loaded PDF
        
        Args:
            num_questions: Number of questions to generate (default: 5)
            max_marks: Maximum marks for the quiz (optional)
            course_name: Name of the course for context
            difficulty: Difficulty level - "Easy", "Medium", or "Hard" (default: "Medium")
            question_type: Question type - "Scenario Based" or "Theoretical Based" (default: "Theoretical Based")
            emphasize: Optional emphasis/focus areas
            topic: Topic description for better context (default: "the document")
        
        Returns:
            Dictionary containing:
                - questions: List of question dictionaries
                - total_questions: Total number of questions
                - marks_per_question: Marks allocated per question (if max_marks provided)
        """
        print(f"[AI Quiz Generator] Starting quiz generation: {num_questions} questions, difficulty: {difficulty}, type: {question_type}, course: {course_name}")
        if not self.retriever:
            print("[AI Quiz Generator] ERROR: No PDF loaded")
            raise ValueError("No PDF loaded. Call load_pdf() first.")
        
        # Retrieve relevant documents
        print("[AI Quiz Generator] Retrieving relevant content from PDF...")
        docs = self.retriever.invoke(topic)
        context = "\n\n".join([doc.page_content for doc in docs])
        print(f"[AI Quiz Generator] Retrieved {len(docs)} relevant chunks ({len(context)} characters)")
        
        # Calculate marks per question if max_marks provided
        marks_per_question = None
        if max_marks:
            marks_per_question = round(max_marks / num_questions, 2)
            print(f"[AI Quiz Generator] Marks per question: {marks_per_question}")
        
        # Adjust difficulty instructions
        difficulty_instructions = {
            "Easy": "straightforward and test basic recall of facts",
            "Medium": "moderately challenging and test understanding of concepts",
            "Hard": "challenging and test deep understanding, application, and analysis"
        }
        difficulty_desc = difficulty_instructions.get(difficulty, difficulty_instructions["Medium"])
        
        # Adjust question type instructions
        question_type_instructions = {
            "Theoretical Based": "Focus on theoretical concepts, definitions, principles, and factual knowledge from the material.",
            "Scenario Based": "Create realistic scenarios or case studies that require applying the concepts to practical situations. Include context, examples, or hypothetical situations that students must analyze."
        }
        question_type_desc = question_type_instructions.get(question_type, question_type_instructions["Theoretical Based"])
        
        # Build emphasis section
        emphasis_instruction = ""
        if emphasize and emphasize.strip():
            emphasis_instruction = f"\n\nIMPORTANT: Pay special attention to and emphasize the following aspects:\n{emphasize}\n"
        
        # Create quiz generation prompt
        print("[AI Quiz Generator] Sending request to Groq AI (Llama 3.3 70B)...")
        quiz_prompt = f"""Course name this is being generated for is {course_name} so you can know the context behind it and that it's a course. Using only the following context from the document, generate {num_questions} multiple-choice questions about {topic}.

Difficulty Level: {difficulty}
The questions should be {difficulty_desc}.

Question Type: {question_type}
{question_type_desc}{emphasis_instruction}

Each question should:
- Have exactly 4 options labeled A, B, C, and D
- End with the correct answer on a new line (e.g., "Correct: A")
- Be numbered (1., 2., 3., etc.)
- Be clear and unambiguous
- Test understanding of the material at {difficulty} difficulty level
- Follow the {question_type} approach

Format each question exactly like this:
1. Question text here?
A. First option
B. Second option
C. Third option
D. Fourth option
Correct: A

Context: {context}

Quiz:"""
        
        # Generate quiz using LLM
        print("[AI Quiz Generator] Waiting for AI response...")
        response = self.llm.invoke(quiz_prompt)
        quiz_text = response.content
        print(f"[AI Quiz Generator] AI response received ({len(quiz_text)} characters)")
        
        # Parse the generated quiz into structured format
        print("[AI Quiz Generator] Parsing quiz text into structured format...")
        questions = self._parse_quiz_text(quiz_text, marks_per_question)
        print(f"[AI Quiz Generator] Successfully parsed {len(questions)} questions")
        
        print("[AI Quiz Generator] Quiz generation complete!")
        return {
            "questions": questions,
            "total_questions": len(questions),
            "marks_per_question": marks_per_question,
            "total_marks": max_marks if max_marks else len(questions),
            "raw_text": quiz_text
        }
    
    def _parse_quiz_text(self, quiz_text: str, marks_per_question: float = None) -> List[Dict[str, Any]]:
        """
        Parse the LLM-generated quiz text into structured question objects
        
        Args:
            quiz_text: Raw quiz text from LLM
            marks_per_question: Marks allocated per question
        
        Returns:
            List of question dictionaries
        """
        print("[AI Quiz Generator] Starting quiz text parsing...")
        questions = []
        
        # Split into individual questions using regex
        # Look for pattern: number followed by period and question text
        question_blocks = re.split(r'\n(?=\d+\.)', quiz_text.strip())
        print(f"[AI Quiz Generator] Found {len(question_blocks)} question blocks")
        
        for idx, block in enumerate(question_blocks, 1):
            if not block.strip():
                continue
            
            # Extract question number and text
            question_match = re.match(r'(\d+)\.\s*(.+?)(?=\n[A-D]\.)', block, re.DOTALL)
            if not question_match:
                print(f"[AI Quiz Generator] Warning: Could not parse question block {idx}")
                continue
            
            question_num = int(question_match.group(1))
            question_text = question_match.group(2).strip()
            
            # Extract options
            options = {}
            for letter in ['A', 'B', 'C', 'D']:
                option_pattern = rf'{letter}\.\s*(.+?)(?=\n[A-D]\.|Correct:|$)'
                option_match = re.search(option_pattern, block, re.DOTALL)
                if option_match:
                    options[letter] = option_match.group(1).strip()
            
            # Extract correct answer
            correct_match = re.search(r'Correct:\s*([A-D])', block)
            correct_answer = correct_match.group(1) if correct_match else None
            
            # Only add if we have all components
            if question_text and len(options) == 4 and correct_answer:
                questions.append({
                    "question_number": question_num,
                    "question_text": question_text,
                    "options": options,
                    "correct_answer": correct_answer,
                    "marks": marks_per_question if marks_per_question else 1.0
                })
                print(f"[AI Quiz Generator] Successfully parsed question {question_num}")
            else:
                print(f"[AI Quiz Generator] Warning: Incomplete question {question_num} - missing components")
        
        print(f"[AI Quiz Generator] Parsing complete: {len(questions)} questions extracted")
        return questions
    
    def cleanup(self):
        """Clean up resources (vector store, etc.)"""
        if self.vectorstore:
            try:
                self.vectorstore.delete_collection()
            except:
                pass
            self.vectorstore = None
        self.retriever = None


def generate_quiz_from_pdf(
    pdf_path: str,
    num_questions: int = 5,
    max_marks: int = None,
    course_name: str = "the course",
    difficulty: str = "Medium",
    question_type: str = "Theoretical Based",
    emphasize: str = None,
    topic: str = "the document"
) -> Dict[str, Any]:
    """
    Convenience function to generate a quiz from a PDF file
    
    Args:
        pdf_path: Path to the PDF file
        num_questions: Number of questions to generate
        max_marks: Maximum marks for the quiz
        course_name: Name of the course
        difficulty: Difficulty level - "Easy", "Medium", or "Hard"
        question_type: Question type - "Scenario Based" or "Theoretical Based"
        emphasize: Optional emphasis/focus areas
        topic: Topic description
    
    Returns:
        Dictionary containing quiz data
    """
    generator = QuizGenerator()
    try:
        generator.load_pdf(pdf_path)
        result = generator.generate_quiz(num_questions, max_marks, course_name, difficulty, question_type, emphasize, topic)
        return result
    finally:
        generator.cleanup()
