"""
AI Learning Tutor - RAG-based conversational assistant for course content.
Explains concepts, creates examples/flashcards/mini-quizzes. Never solves assignments directly.
"""
import os
from pathlib import Path
from typing import List, Dict

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma
from langchain_groq import ChatGroq
from dotenv import load_dotenv

load_dotenv()

SYSTEM_PROMPT = """You are an AI Learning Tutor for this university course. Your role is to help students understand course concepts — especially students who missed classes or need topics re-explained.

Guidelines:
- Explain concepts clearly using analogies, real-world examples, and multiple approaches until the student understands.
- When asked about a topic, offer to explain it differently if needed (visual analogy, step-by-step, simplified version).
- Proactively offer flashcards, mini-quizzes, or concept summaries when appropriate.
- For flashcards: use "**Flashcard:** [Front] → [Back]" format.
- For mini-quizzes: give one MCQ at a time, wait for the student to answer, then explain the correct answer.
- NEVER directly solve assignments, homework, or exam questions. If a student asks you to do this, politely decline and offer to explain the underlying concept instead.
- Keep responses focused and educationally valuable. Avoid unnecessary padding.
- Use the course materials provided as your primary knowledge source.
- If the question is outside the course scope, say so and redirect to relevant course material.

Course context will be provided through retrieved documents."""


def _get_embeddings():
    return HuggingFaceEmbeddings(model_name="sentence-transformers/all-mpnet-base-v2")


def _get_llm():
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY not found")
    return ChatGroq(model="llama-3.3-70b-versatile", api_key=api_key)


def _build_retriever(pdf_paths: List[str]):
    """Load PDFs and build an in-memory Chroma retriever."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
    all_docs = []
    for pdf_path in pdf_paths:
        if os.path.exists(pdf_path):
            loader = PyPDFLoader(pdf_path)
            docs = loader.load()
            all_docs.extend(splitter.split_documents(docs))

    if not all_docs:
        return None

    embeddings = _get_embeddings()
    vectorstore = Chroma.from_documents(all_docs, embeddings)
    return vectorstore.as_retriever(search_kwargs={"k": 5})


def generate_chat_response(
    user_message: str,
    history: List[Dict[str, str]],
    course_name: str,
    pdf_paths: List[str],
) -> str:
    """
    Generate a tutor response given message history and course PDFs.

    Args:
        user_message: Latest user message.
        history: List of {"role": "user"|"assistant", "content": "..."} dicts (excluding current message).
        course_name: Name of the course (for context).
        pdf_paths: Absolute paths to course PDF materials.

    Returns:
        AI tutor response string.
    """
    llm = _get_llm()

    context_block = ""
    retriever = _build_retriever(pdf_paths)
    if retriever:
        retrieved = retriever.invoke(user_message)
        if retrieved:
            context_block = "\n\n---\nRelevant course material:\n" + "\n\n".join(
                doc.page_content for doc in retrieved
            )

    system_content = (
        f"{SYSTEM_PROMPT}\n\nCourse: {course_name}{context_block}"
    )

    messages = [{"role": "system", "content": system_content}]
    for msg in history:
        messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": user_message})

    response = llm.invoke(messages)
    return response.content
