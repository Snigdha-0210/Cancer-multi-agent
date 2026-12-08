import threading
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.dev_config import is_mock_mode
from backend.graph.mock_workflow import run_mock_workflow


app = FastAPI(
    title="Cancer Multi-Agent AI System",
    description=(
        "High-precision clinical decision support API powered by LangGraph "
        "StateGraph orchestration, grounded oncology RAG (103 textbooks & "
        "guidelines, 31,498 knowledge units), DuckDuckGo search, deterministic "
        "safety guardrails, and fail-closed conservative verification."
    ),
    version="0.4.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

_JOBS: dict[str, dict] = {}
_JOBS_LOCK = threading.Lock()


class QuestionRequest(BaseModel):
    question: str


def _execute_question(question: str) -> dict:
    """Execute a question in mock or live mode and return the API payload."""
    # DEVELOPMENT / MOCK MODE stays independent of the RAG/PyTorch stack.
    if is_mock_mode():
        return {
            "question": question,
            **run_mock_workflow(question),
        }

    # LIVE MODE imports live workflow lazily to keep mock mode lightweight.
    from backend.graph.workflow import workflow
    from backend.graph.final_node import build_final_response

    initial_state = {
        "question": question,
        "verification_attempts": 0,
        "errors": [],
    }

    final_state = workflow.invoke(initial_state)
    response = build_final_response(final_state)

    return {
        "question": question,
        **response,
        "mode": "live",
    }


def _run_background_job(job_id: str, question: str) -> None:
    """Run a multi-agent query in a background thread so polling never times out."""
    try:
        result = _execute_question(question)
        with _JOBS_LOCK:
            _JOBS[job_id] = {
                "job_id": job_id,
                "status": "done",
                "question": question,
                "result": result,
            }
    except Exception as error:
        print(f"Background workflow execution error ({job_id}): {error}")
        with _JOBS_LOCK:
            _JOBS[job_id] = {
                "job_id": job_id,
                "status": "error",
                "question": question,
                "error": (
                    "The AI service is temporarily unavailable. "
                    "Please try again later."
                ),
            }


@app.get("/")
def root():
    return {
        "status": "ok",
        "message": "Cancer Multi-Agent AI backend is running.",
        "mode": "mock" if is_mock_mode() else "live",
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "mode": "mock" if is_mock_mode() else "live",
    }


@app.post("/ask")
def ask_question(request: QuestionRequest):
    question = request.question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty.",
        )

    try:
        return _execute_question(question)

    except Exception as error:
        print(f"Workflow execution error: {error}")

        raise HTTPException(
            status_code=503,
            detail=(
                "The AI service is temporarily unavailable. "
                "Please try again later."
            ),
        )


@app.post("/ask_async")
def ask_question_async(request: QuestionRequest):
    question = request.question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty.",
        )

    job_id = uuid.uuid4().hex
    with _JOBS_LOCK:
        # Keep only recent jobs so memory stays bounded.
        if len(_JOBS) > 50:
            oldest_key = next(iter(_JOBS))
            _JOBS.pop(oldest_key, None)
        _JOBS[job_id] = {
            "job_id": job_id,
            "status": "running",
            "question": question,
        }

    worker = threading.Thread(
        target=_run_background_job,
        args=(job_id, question),
        daemon=True,
    )
    worker.start()

    return {
        "job_id": job_id,
        "status": "running",
        "question": question,
    }


@app.get("/ask_status/{job_id}")
def get_question_status(job_id: str):
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)

    if not job:
        raise HTTPException(
            status_code=404,
            detail="Job not found.",
        )

    if job["status"] == "done":
        return {
            "job_id": job_id,
            "status": "done",
            **job["result"],
        }

    if job["status"] == "error":
        return {
            "job_id": job_id,
            "status": "error",
            "question": job.get("question", ""),
            "error": job.get("error", "Workflow execution failed."),
        }

    return {
        "job_id": job_id,
        "status": "running",
        "question": job.get("question", ""),
    }