import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi import HTTPException
import sys
sys.path.append(str(Path(__file__).resolve().parent.parent))
from sqlalchemy.orm import Session
from fastapi import Depends
from backend.database import get_db
from backend.models import Conversation, Message
from sqlalchemy import func

from src.generate_answer import load_rag_resources, ask_papermind

app = FastAPI(title="PaperMind API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

METADATA_DIR = Path(__file__).resolve().parent.parent / "data/papers/metadata"


def get_value(metadata, field):
    return metadata.get(field, {}).get("value")


@app.get("/")
def home():
    return {"message": "PaperMind API is running"}


@app.get("/api/papers")
def get_papers():
    papers = []

    for file in sorted(METADATA_DIR.glob("paper_*.json")):
        data = json.loads(file.read_text(encoding="utf-8"))

        publication_date = get_value(data, "publication_date") or {}
        
        papers.append({
            "id": data.get("document_id"),
            "title": get_value(data, "title"),
            "authors": get_value(data, "authors") or [],
            "abstract": get_value(data, "abstract"),
            "doi": get_value(data, "doi"),
            "journal": get_value(data, "journal"),
            "year": publication_date.get("year"),
            "keywords": get_value(data, "keywords") or [],
        })

    return {
        "total": len(papers),
        "papers": papers
    }

@app.get("/api/papers/{paper_id}")
def get_paper(paper_id: str):
    for file in METADATA_DIR.glob("paper_*.json"):
        data = json.loads(file.read_text(encoding="utf-8"))

        if data.get("document_id") == paper_id:
            publication_date = get_value(data, "publication_date") or {}

            return {
                "id": data.get("document_id"),
                "title": get_value(data, "title"),
                "authors": get_value(data, "authors") or [],
                "abstract": get_value(data, "abstract"),
                "doi": get_value(data, "doi"),
                "journal": get_value(data, "journal"),
                "publisher": get_value(data, "publisher"),
                "year": publication_date.get("year"),
                "keywords": get_value(data, "keywords") or [],
                "volume": get_value(data, "volume"),
                "issue": get_value(data, "issue"),
                "pages": get_value(data, "pages"),
            }

    return {"error": "Paper not found"}

from functools import lru_cache
from pydantic import BaseModel

class ChatRequest(BaseModel):
    question: str
    conversation_id: int | None = None

@lru_cache(maxsize=1)
def get_rag_resources():
    return load_rag_resources()


@app.post("/api/chat")
def chat(request: ChatRequest, db: Session = Depends(get_db)):

    question = request.question.strip()

    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    try:
        # 1. Get existing conversation or create a new one
        if request.conversation_id is not None:
            conversation = db.query(Conversation).filter(
                Conversation.id == request.conversation_id
            ).first()

            if conversation is None:
                raise HTTPException(
                    status_code=404,
                    detail="Conversation not found"
                )
        else:
            conversation = Conversation(title=question[:50])
            db.add(conversation)
            db.flush()

        # 2. Save user message
        user_message = Message(
            conversation_id=conversation.id,
            role="user",
            content=question
        )
        db.add(user_message)

        # 3. Generate RAG answer
        resources = get_rag_resources()
        result = ask_papermind(question, resources)

        # 4. Save assistant response
        assistant_message = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=result["answer"],
            sources=result["sources"]
        )
        db.add(assistant_message)

        # 5. Update conversation timestamp
        conversation.updated_at = func.now()

        db.commit()

        return {
            "conversation_id": conversation.id,
            "answer": result["answer"],
            "sources": result["sources"]
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))




@app.get("/api/conversations")
def get_conversations(db: Session = Depends(get_db)):

    conversations = (
        db.query(Conversation)
        .order_by(Conversation.updated_at.desc())
        .all()
    )

    return [
        {
            "id": conversation.id,
            "title": conversation.title,
            "created_at": conversation.created_at,
            "updated_at": conversation.updated_at
        }
        for conversation in conversations
    ]




@app.get("/api/conversations/{conversation_id}")
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db)
):
    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    messages = db.query(Message).filter(
        Message.conversation_id == conversation_id
    ).order_by(Message.created_at.asc(), Message.id.asc()).all()

    return {
        "id": conversation.id,
        "title": conversation.title,
        "messages": [
            {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "sources": message.sources,
                "created_at": message.created_at
            }
            for message in messages
        ]
    }



@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    db: Session = Depends(get_db)
):
    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    db.delete(conversation)
    db.commit()

    return {
        "message": "Conversation deleted successfully"
    }
