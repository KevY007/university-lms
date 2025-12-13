print("Starting the chatbot...")
# from langchain.document_loaders import PyPDFLoader
from langchain_community.document_loaders import PyPDFLoader

print("Importing PyPDFLoader...")
# from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_text_splitters import RecursiveCharacterTextSplitter

# from langchain_community.text_splitter import RecursiveCharacterTextSplitter
print("Importing RecursiveCharacterTextSplitter...")
from langchain_huggingface import HuggingFaceEmbeddings

# from langchain.vectorstores import Chroma
print("Importing HuggingFaceEmbeddings...")
from langchain_chroma import Chroma

print("Importing Chroma...")


# from langchain_cerebras import ChatCerebras

# print("Importing ChatCerebras...")

# from langchain.chains import RetrievalQA
# from langchain_community.chains import RetrievalQA

# from langchain.chains.retrieval_qa.base import RetrievalQA
# from langchain.chains import create_retrieval_chain
# from langchain.chains import RetrievalQA

# from langchain_community.chains import RetrievalQA

# from langchain.chains.retrieval_qa.base import RetrievalQA
# from langchain_community.chains.retrieval_qa.base import RetrievalQA

print("Importing RetrievalQA...")
# from langchain.prompts import PromptTemplate
# from langchain.prompts import PromptTemplate

print("Importing PromptTemplate...")

import re

print("Importing re...")

import os

print("Importing os...")

from dotenv import load_dotenv

print("Importing load_dotenv...")

from langchain_groq import ChatGroq

print("Importing ChatGroq")




# from langchain_core.prompts import PromptTemplate
from langchain_core.prompts import PromptTemplate
from langchain_core.runnables import RunnablePassthrough
# from langchain.chains.combine_documents import create_stuff_documents_chain
# from langchain.chains.combine_documents import create_stuff_documents_chain
# from langchain.chains import create_retrieval_chain



# loading env
load_dotenv()
print("Env loaded successfully")

# if os.environ["CEREBRAS_API_KEY"] is not None:
#     print("CEREBRAS_API_KEY is set")
    
if os.environ.get("GROQ_API_KEY", None) is not None:
    print("GROQ_API_KEY is set")
else:
    print("GROQ_API_KEY is not set")


persist_directory = "chroma_db"


print("Loading documents...")


file_path = "COMPUTER-SCIENCE.pdf"
# file_path = "/content/Python Programming.pdf"
loader = PyPDFLoader(file_path)
documents = loader.load()
print("Documents loaded successfully")


text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
splits = text_splitter.split_documents(documents)

embeddings = HuggingFaceEmbeddings()

# Explicit model for clarity
embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-mpnet-base-v2")
print("Embeddings loaded successfully")

# chroma_db = Chroma.from_documents(documents=splits, embedding=embeddings, persist_directory=persist_directory)
# print("Chroma database created successfully")


# vectorstore = Chroma.from_documents(
#     collection_name="my_collection",
#     documents=splits,
#     embedding=embeddings,
#     # persist_directory="./chroma_db",
# )

vectorstore = Chroma(persist_directory=persist_directory, embedding_function=embeddings)
print("Vector database created successfully")
retriever = vectorstore.as_retriever()
print("Retriever created successfully")


# llm = ChatCerebras(
    # model="llama-3.3-70b",
    # model="qwen-3-32b",
#     model="llama-3.3-70b",
# )

llm = ChatGroq(
    model="llama-3.3-70b-versatile",
)

retriever = vectorstore.as_retriever()


# Custom prompt for general QA (encourages using context but allows reasoning)
qa_prompt = PromptTemplate(
    input_variables=["context", "question"],
    template="""Use the following pieces of context to answer the question. If the context doesn't have enough information, say so briefly.
    Context: {context}
    Question: {question}
    Answer:""",
)

# qa_chain = RetrievalQA.from_chain_type(
#     llm=llm,
#     retriever=retriever,
#     chain_type="stuff",  # Default, but explicit
#     return_source_documents=True,  # Optional: Returns sources for debugging
#     chain_type_kwargs={"prompt": qa_prompt},  # Use custom prompt
# )

# Create the document chain
# document_chain = create_stuff_documents_chain(llm, qa_prompt)

# Create the retrieval chain
# qa_chain = create_retrieval_chain(retriever, document_chain)



def generate_quiz(query):
    """Generates a quiz based on the document using targeted retrieval and a custom prompt."""
    # Extract topic for better retrieval (e.g., remove "generate quiz" phrasing)
    topic = re.sub(r"(?i)generate.*quiz about", "", query).strip()
    if not topic:
        topic = query  # Fallback to full query

    # Retrieve relevant docs (increase k if needed for more context)
    docs = retriever.invoke(topic)
    print("docs", docs)
    context = "\n\n".join([doc.page_content for doc in docs])
    print("context", context)

    # Parse number of questions (default 5)
    num_match = re.search(r"\d+", query)
    num_questions = int(num_match.group()) if num_match else 5
    print("num_match", num_match)
    print("num_questions", num_questions)

    # Custom prompt for quiz generation
    quiz_prompt = f"""Using only the following context from the document, generate {num_questions} multiple-choice questions about {topic}.
Each question should have 4 options (A-D) and end with the correct answer (e.g., Correct: A).
If the context is insufficient, state that briefly and stop.

Context: {context}

Quiz:"""

    # Invoke LLM directly for generation
    response = llm.invoke(quiz_prompt)
    return (
        response.content
    )  # Adjust based on your LLM's output format (e.g., .content or .text)


result = generate_quiz("Generate a 15 question quiz about HEC.")


print("\n\n\nResult:", result)
