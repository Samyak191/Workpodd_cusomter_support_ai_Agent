from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from loguru import logger
import uuid
import io

from src.agent.agent import run_agent
from src.agent.voice import transcribe_audio, synthesize_speech
from src.database.models import init_db, seed_data, get_connection

# ─── Startup ─────────────────────────────────────────────────────────────────

app = FastAPI(
    title="AI Refund Agent",
    description="AI-powered customer support agent for e-commerce refunds",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

sessions = {}
voice_replies = {}  # session_id -> last text reply, used to synthesize audio on demand


@app.on_event("startup")
async def startup():
    init_db()
    seed_data()
    logger.info("AI Refund Agent API started.")


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    response: str
    reasoning_logs: List[Dict[str, Any]]


class RefundRecord(BaseModel):
    request_id: str
    order_id: str
    customer_id: str
    reason: str
    status: str
    decision: str
    created_at: str


@app.get("/health")
async def health():
    return {"status": "ok", "service": "AI Refund Agent"}


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Main chat endpoint — processes customer messages through the agent."""
    session_id = request.session_id or str(uuid.uuid4())
    if session_id not in sessions:
        sessions[session_id] = []

    history = sessions[session_id]
    logger.info(f"Session {session_id}: {request.message!r}")

    result = run_agent(request.message, history)

    sessions[session_id].append({"role": "user", "content": request.message})
    sessions[session_id].append({"role": "assistant", "content": result["response"]})

    return ChatResponse(
        session_id=session_id,
        response=result["response"],
        reasoning_logs=result["reasoning_logs"],
    )


@app.post("/voice-chat")
async def voice_chat(audio: UploadFile = File(...), session_id: Optional[str] = None):
    """
    Voice version of /chat: transcribes audio via Groq Whisper, runs the
    transcript through the existing agent, and returns a link to fetch the
    synthesized spoken reply.
    """
    audio_bytes = await audio.read()

    try:
        transcript = transcribe_audio(audio_bytes, filename=audio.filename or "audio.webm")
    except Exception as e:
        logger.error(f"Voice transcription failed: {e}")
        raise HTTPException(status_code=502, detail="Could not transcribe audio. Please try again.")

    if not transcript:
        raise HTTPException(status_code=400, detail="No speech detected in the recording.")

    sid = session_id or str(uuid.uuid4())
    if sid not in sessions:
        sessions[sid] = []

    history = sessions[sid]
    logger.info(f"Voice session {sid}: {transcript!r}")

    result = run_agent(transcript, history)

    sessions[sid].append({"role": "user", "content": transcript})
    sessions[sid].append({"role": "assistant", "content": result["response"]})

    voice_replies[sid] = result["response"]

    return {
        "session_id": sid,
        "transcript": transcript,
        "response": result["response"],
        "reasoning_logs": result["reasoning_logs"],
        "audio_url": f"/voice-chat/audio/{sid}",
    }


@app.get("/voice-chat/audio/{session_id}")
async def voice_chat_audio(session_id: str):
    """Synthesizes and streams back the spoken version of the last agent reply for this session."""
    text = voice_replies.get(session_id)
    if not text:
        raise HTTPException(status_code=404, detail="No reply found for this session.")

    try:
        audio_bytes = synthesize_speech(text)
    except Exception as e:
        logger.error(f"Voice synthesis failed: {e}")
        raise HTTPException(status_code=502, detail="Could not synthesize speech.")

    return StreamingResponse(io.BytesIO(audio_bytes), media_type="audio/wav")


@app.get("/admin/refunds")
async def get_refunds():
    """Admin endpoint — returns all refund requests."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 
            r.request_id, r.order_id, r.customer_id,
            r.reason, r.status, r.decision, r.created_at,
            c.name as customer_name, o.product, o.amount
        FROM refund_requests r
        JOIN customers c ON r.customer_id = c.customer_id
        JOIN orders o ON r.order_id = o.order_id
        ORDER BY r.created_at DESC
    """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


@app.get("/admin/customers")
async def get_customers():
    """Admin endpoint — returns all customers with orders."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT c.*, o.order_id, o.product, o.amount, 
               o.status, o.purchase_date, o.category
        FROM customers c
        JOIN orders o ON c.customer_id = o.customer_id
        ORDER BY c.customer_id
    """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


@app.delete("/admin/session/{session_id}")
async def clear_session(session_id: str):
    """Clear a chat session."""
    if session_id in sessions:
        del sessions[session_id]
    if session_id in voice_replies:
        del voice_replies[session_id]
    return {"status": "cleared"}


# Mount frontend
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")