"""P046 prompt-to-requirements & ambiguity clarification flow."""
from __future__ import annotations

def draft_spec(prompt: str) -> dict:
    clean = (prompt or "").strip()
    if not clean:
        raise ValueError("Prompt cannot be empty")
    questions = []
    if len(clean.split()) < 4:
        questions.append("Specify target file/module and expected verification criterion.")
    if "deploy" in clean.lower() or "publish" in clean.lower():
        questions.append("Confirm whether external deployment is explicitly authorized.")
    return {
        "raw_prompt": clean,
        "status": "NEEDS_CLARIFICATION" if questions else "SPEC_READY",
        "requirements": [f"Implement requested behavior: {clean}"],
        "acceptance": ["Real automated test passes with exit code 0 and zero skips"],
        "clarifying_questions": questions,
    }
