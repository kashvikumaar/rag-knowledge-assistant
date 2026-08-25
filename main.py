from fastapi import FastAPI
from pydantic import BaseModel
import requests
import os
from dotenv import load_dotenv

from langchain_community.vectorstores import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

# Load API key
load_dotenv(dotenv_path="C:/Users/Kashvi/OneDrive - Manipal Academy of Higher Education/Desktop/RAG App/.env")
api_key = os.getenv("OPENROUTER_API_KEY")

app = FastAPI()

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load vector DB
embedding = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")

vectordb = Chroma(
    persist_directory="./db",
    embedding_function=embedding
)

# Request schema
class QueryRequest(BaseModel):
    question: str

# RAG function
def rag_query(question):
    docs = vectordb.similarity_search(f"Explain: {question}", k=5)
    context = "\n".join([d.page_content for d in docs])

    prompt = f"""
    Answer in 2-3 sentences only. Be concise.

    Context:
    {context}

    Question:
    {question}
    """

    url = "https://openrouter.ai/api/v1/chat/completions"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    data = {
        "model": "meta-llama/llama-3-8b-instruct",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 150
    }

    res = requests.post(url, headers=headers, json=data)
    response_json = res.json()

    if "choices" in response_json:
        return response_json["choices"][0]["message"]["content"]
    else:
        return response_json

# API endpoint
@app.post("/ask")
def ask(req: QueryRequest):
    answer = rag_query(req.question)
    return {"answer": answer}