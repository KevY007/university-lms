# UniWise System Architecture - Simple Explanation

## Overview
UniWise is a smart Learning Management System (LMS) that combines traditional academic features with advanced AI-powered handwriting verification to prevent cheating and ensure authentic student work.

## System Architecture

The UniWise system consists of three main components:

### 1. Frontend (User Interface)
- Built with **Next.js** (React framework)
- Runs on port 3000
- Provides user-friendly interface for students, faculty, and administrators
- Allows course management, assignment submission, and quiz taking
- Shows real-time progress during handwriting verification

### 2. Backend (Business Logic & AI Processing)
- Built with **FastAPI** (Python web framework)
- Runs on port 8000
- Handles authentication, database operations, and core functionality
- Contains the advanced handwriting verification system
- Integrates with AI services for OCR (text recognition) and content generation

### 3. AI Chatbot
- Built with **LangChain** and **Groq API**
- Uses Llama 3.3 70B model for intelligent responses
- Processes course materials to generate quizzes and answer questions
- Implements RAG (Retrieval-Augmented Generation) for accurate responses

## Key Features

### Handwriting Verification System
The most innovative part of UniWise is its 4-phase handwriting verification process:

1. **Baseline Enrollment**: Students upload 3-5 handwriting samples that become their "signature" for verification
2. **Quality Assessment**: Images are enhanced and checked for sufficient quality
3. **Assignment Submission**: Students submit handwritten assignments as PDFs or images
4. **Forensic Analysis**: AI compares submitted work with baseline samples to verify authenticity

### Academic Features
- Course management system
- Assignment and quiz creation
- Student enrollment and grading
- File uploads for course materials
- Plagiarism detection

## Frontend Component (Next.js Application)

The frontend is built with **Next.js 15** and provides the user interface for the entire system:

### Technology Stack
- **Framework**: Next.js 15 with App Router
- **Language**: TypeScript for type safety
- **Styling**: Tailwind CSS for responsive design
- **State Management**: Redux Toolkit
- **HTTP Client**: Axios for API calls

### Key Features
- **Role-based access**: Different views for students, faculty, and administrators
- **Course management**: Browse courses, view assignments, take quizzes
- **Real-time progress tracking**: Shows handwriting verification progress (0-100%)
- **Responsive design**: Works on desktop and mobile devices
- **Dark/Light mode**: User preference for visual comfort

### Directory Structure
- `src/app/_components/` - Shared UI components (navbar, sidebar, modals)
- `src/app/courses/` - Course-related pages and components
- `src/app/dashboard/` - Role-specific dashboards
- `src/app/login/` - Authentication pages
- `src/lib/api.ts` - Centralized API client for backend communication

The frontend communicates with the backend through RESTful API endpoints and displays results including handwriting verification reports.

## Backend Component (FastAPI Application)

The backend is built with **FastAPI** and handles all business logic, database operations, and the sophisticated handwriting verification system:

### Technology Stack
- **Framework**: FastAPI (Python async web framework)
- **Database**: PostgreSQL with SQLAlchemy ORM
- **Authentication**: JWT tokens with role-based access
- **Machine Learning**: PyTorch, OpenCV, Google Generative AI
- **Image Processing**: OpenCV, Pillow, PyMuPDF

### Key Features
- **RESTful API**: Endpoints for all system functionality
- **Authentication System**: Login, registration, JWT token management
- **Course Management**: CRUD operations for courses, assignments, quizzes
- **Advanced Handwriting Verification**: 4-phase forensic analysis system
- **File Management**: Secure upload and storage of documents and images

### Handwriting Verification Pipeline
The backend's most sophisticated feature is its 4-phase handwriting verification system:

1. **Feature Extraction**: Extracts unique characteristics from handwriting samples
2. **OCR Processing**: Converts handwritten text to digital text using Gemini AI
3. **Writer Verification**: Compares submitted work with baseline samples using advanced algorithms
4. **Plagiarism Detection**: Checks for similarities with course materials using TF-IDF

### Directory Structure
- `app/api/routers/` - API endpoints (auth, assignments, courses, forensics, etc.)
- `app/api/functions/` - Business logic implementations
- `app/models/` - Database models (SQLAlchemy)
- `app/schemas/` - Pydantic schemas for validation
- `app/utils/` - Utility functions (image processing, OCR, verification)
- `data/` - File storage for course materials and handwriting samples

The backend uses a sophisticated database schema with tables for users, courses, assignments, and forensic analysis results.

## Chatbot Component (AI Assistant)

The chatbot is an intelligent assistant built with **LangChain** that enhances the learning experience:

### Technology Stack
- **Framework**: LangChain for building AI applications
- **AI Model**: Llama 3.3 70B via Groq API
- **Embeddings**: HuggingFace embeddings (all-mpnet-base-v2)
- **Vector Database**: ChromaDB for document storage and retrieval
- **Document Processing**: PyPDFLoader for PDF parsing

### Key Features
- **RAG System**: Retrieves relevant information from course materials to answer questions
- **Quiz Generation**: Creates customized quizzes based on course content
- **Intelligent Responses**: Provides context-aware answers to student questions
- **Document Processing**: Loads and understands PDF course materials

### Functionality
The chatbot processes uploaded course materials (like "COMPUTER-SCIENCE.pdf") and creates a vector database of the content. When users ask questions or request quizzes, it retrieves relevant information and generates responses using the Llama 3.3 70B model.

The system uses a custom prompt template to ensure responses are based on the provided context while allowing for intelligent reasoning when needed.

## Overall System Workflow

Here's how the UniWise system works from start to finish:

### 1. User Registration & Setup
- Students, faculty, and admins register through the frontend
- JWT tokens are issued for secure access
- Users are assigned appropriate roles and permissions

### 2. Handwriting Baseline Enrollment
- Students upload 3-5 handwriting samples through the frontend
- Backend validates image quality (resolution, contrast, text coverage)
- Approved samples are stored in the database and file system
- These become the student's "handwriting signature" for future verification

### 3. Course & Assignment Creation
- Faculty create courses, assignments, and quizzes through the frontend
- Course materials (PDFs, documents) are uploaded to the backend
- Students enroll in courses and access materials

### 4. Assignment Submission & Verification
- Students submit handwritten assignments as PDFs or images
- Backend triggers the 4-phase forensic analysis:
  - Updates submission status to "pending" and progress to 0%
  - Extracts handwriting features from the submission
  - Performs OCR to convert handwriting to text
  - Compares submission with student's baseline samples
  - Checks for plagiarism against course materials
  - Updates progress in real-time (0% → 25% → 50% → 75% → 100%)
- Results are stored in the database with verification status

### 5. Results Display
- Frontend shows real-time progress during analysis
- Once complete, displays verification results (verified, uncertain, or flagged)
- Faculty can review flagged submissions for potential academic dishonesty

### 6. AI Assistance
- Students can interact with the chatbot for help with course materials
- Chatbot generates quizzes based on course content
- Provides intelligent answers to questions based on stored documents

The system ensures academic integrity by combining traditional LMS features with cutting-edge AI technology to verify that submitted work is genuinely produced by the enrolled student.