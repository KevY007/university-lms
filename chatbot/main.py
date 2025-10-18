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

chroma_db = Chroma.from_documents(documents=splits, embedding=embeddings, persist_directory="chroma_db")
print("Chroma database created successfully")

chroma_db.persist()
print("Chroma database persisted successfully")
