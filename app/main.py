import io
import os
from datetime import datetime

from fastapi import FastAPI, UploadFile, File, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from .db import Base, engine, get_db
from .models import Document, Data
from .schemas import DocumentOut
from pypdf import PdfReader
import requests
import numpy as np
from sentence_transformers import SentenceTransformer
from sqlalchemy import select
from .models import Embedding
app = FastAPI()

# Enable permissive CORS for the simple frontend; adjust in production
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend static files if the `frontend` folder exists
static_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))
if os.path.isdir(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    # load embedding model once
    global embed_model
    try:
        embed_model = SentenceTransformer("all-MiniLM-L6-v2")
    except Exception:
        embed_model = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/upload-pdf")
def upload_pdf(file: UploadFile = File(...), db: Session = Depends(get_db)):
    if file.content_type != "application/pdf":
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    contents = file.file.read()
    try:
        reader = PdfReader(io.BytesIO(contents))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid PDF file: {e}")

    doc = Document(filename=file.filename, uploaded_at=datetime.utcnow())
    db.add(doc)
    db.commit()
    db.refresh(doc)

    for i, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""

        requests.post("http://localhost:11434/api/chat", data={
        "model": "gemma3",
        "messages": [{ "role": "user", "content": f"Extract data from this PDF page text: {text} in form of customer_name, consultant_name, skill, data, created_by" }]
        })
        p = Data(document_id=doc.id, page_number=i, data=text)
        db.add(p)

    db.commit()

    return {"document_id": doc.id, "pages": len(reader.pages)}


def compute_embedding(text: str):
    if embed_model is None:
        raise RuntimeError("Embedding model not loaded. Install sentence-transformers and a model.")
    vec = embed_model.encode(text, convert_to_numpy=True)
    # ensure float32
    return vec.astype(np.float32)


@app.post("/embed-document/{document_id}")
def embed_document(document_id: int, db: Session = Depends(get_db)):
    # compute embeddings for all Data rows in a document and store them
    datas = db.query(Data).filter(Data.document_id == document_id).all()
    if not datas:
        raise HTTPException(status_code=404, detail="No data rows found for document")

    for d in datas:
        text = d.data if d.data else ""
        try:
            vec = compute_embedding(text)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Embedding error: {e}")
        emb = Embedding(data_id=d.id, vector=vec.tobytes(), dim=int(vec.shape[0]))
        db.add(emb)

    db.commit()
    return {"document_id": document_id, "embedded_rows": len(datas)}


def vector_search(db: Session, query_vec: np.ndarray, top_k: int = 5):
    # load all embeddings and compute cosine similarity
    rows = db.query(Embedding).all()
    ids = []
    vecs = []
    for r in rows:
        ids.append(r.data_id)
        arr = np.frombuffer(r.vector, dtype=np.float32)
        vecs.append(arr)
    if not vecs:
        return []
    mat = np.vstack(vecs)
    # normalize
    def norm(a):
        return a / (np.linalg.norm(a) + 1e-12)
    qn = norm(query_vec)
    mats = np.array([norm(v) for v in mat])
    sims = mats.dot(qn)
    top_idx = np.argsort(-sims)[:top_k]
    results = []
    for idx in top_idx:
        results.append({"data_id": ids[int(idx)], "score": float(sims[int(idx)])})
    return results


def call_ollama_chat(system_prompt: str, user_prompt: str, model: str = "gemma3"):
    # prefer Ollama HTTP API if available
    url = os.getenv("OLLAMA_HTTP", "http://localhost:11434/api/chat")
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    try:
        r = requests.post(url, json=payload, timeout=30)
        r.raise_for_status()
        data = r.json()
        # Ollama HTTP chat API may return choices or content structure; try to extract text
        if isinstance(data, dict) and "choices" in data:
            return data["choices"][0]["message"]["content"]
        if isinstance(data, dict) and "output" in data:
            return data["output"]
        return data
    except Exception as e:
        raise RuntimeError(f"Ollama chat call failed: {e}")


@app.post("/chat")
def chat(query: str, top_k: int = 4, db: Session = Depends(get_db)):
    # embed query
    try:
        qvec = compute_embedding(query)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    hits = vector_search(db, qvec, top_k=top_k)
    contexts = []
    for h in hits:
        data_row = db.query(Data).filter(Data.id == h["data_id"]).first()
        if data_row:
            contexts.append({"score": h["score"], "text": data_row.data, "page": data_row.page_number})

    # build prompt for Ollama
    system = "You are a helpful analyst with access to document page snippets. Use the provided context to answer the user's question."
    user_prompt = f"Context snippets:\n{json.dumps(contexts, ensure_ascii=False, indent=2)}\n\nUser question: {query}"
    try:
        resp = call_ollama_chat(system, user_prompt)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"answer": resp, "contexts": contexts}


@app.post("/make-dashboard")
def make_dashboard(prompt: str, document_id: int | None = None, db: Session = Depends(get_db)):
    # gather data context (optionally for a document)
    context = []
    if document_id:
        rows = db.query(Data).filter(Data.document_id == document_id).limit(50).all()
        for r in rows:
            context.append({"id": r.id, "page": r.page_number, "data": r.data})

    system = "You are a dashboard generator. Given document data and a user's natural-language instruction, produce a JSON dashboard specification. The output must be a single JSON object describing charts, fields, and layout."
    user_prompt = f"Document context:\n{json.dumps(context, ensure_ascii=False)}\n\nUser request:\n{prompt}\n\nReturn only JSON."
    try:
        out = call_ollama_chat(system, user_prompt, model=os.getenv("OLLAMA_DASH_MODEL", "gemma3"))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    # try parse JSON
    try:
        spec = json.loads(out) if isinstance(out, str) else out
    except Exception:
        spec = {"raw": out}
    return {"dashboard": spec}


@app.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(document_id: int, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@app.get("/documents")
def list_documents(db: Session = Depends(get_db)):
    docs = db.query(Document).order_by(Document.uploaded_at.desc()).all()
    return [{"id": d.id, "filename": d.filename, "uploaded_at": d.uploaded_at.isoformat()} for d in docs]


@app.get("/static/index.html")
def frontend_index():
    return {"info": "Frontend available under /static/ if files are present"}

