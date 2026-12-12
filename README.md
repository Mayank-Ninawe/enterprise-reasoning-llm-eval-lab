
# RuleTrace

**Enterprise Document Reasoning and Verification Platform**

RuleTrace is an evidence-first document intelligence platform designed
to analyze enterprise expense claims using policy retrieval,
structured reasoning, deterministic calculations and independent
evidence verification.

## Core Capabilities

- Multi-document analysis
- Policy-based reasoning
- Hybrid document retrieval
- Tool-assisted calculations
- Evidence-grounded decisions
- Abstention and human review
- LLM benchmarking and fine-tuning
- Research evaluation and error analysis

## Technology Stack

### Frontend
React, TypeScript, Vite, Tailwind CSS,
Three.js, React Three Fiber and Motion.

### Backend
Python, FastAPI and Pydantic.

### Machine Learning
PyTorch, Hugging Face Transformers,
PEFT, TRL and QLoRA.

### Retrieval
BM25, Sentence Transformers and FAISS.

## Project Status

Phase 4 adds local asynchronous document processing, a PostgreSQL-backed job queue, per-page PDF OCR decisions, structured spreadsheet reading, and deterministic evidence-backed extraction. Phase 5B adds canonical policy-rule AST evaluation, event-backed effective intervals, clause/document provenance, asynchronous reasoning runs, deterministic receipt calculations, and independent verification. See [Phase 4 local setup](docs/deployment/phase-4-local-setup.md), [Phase 4 architecture](docs/architecture/phase-4-document-processing.md), and [Phase 5 policy reasoning architecture](docs/architecture/phase-5-policy-reasoning-architecture.md).

## Synthetic Phase 5B Demo

The local demo creates clearly labelled synthetic policy and receipt documents, a separate synthetic case, and an asynchronous reasoning run. It refuses non-development/non-local database targets and unrelated queued document or reasoning work. The invented policy is for demonstration only and is not real company policy.

With the local API and reasoning worker running, execute:

```powershell
.\.venv\Scripts\python.exe scripts\run_synthetic_demo.py
```

The immutable reasoning trace is written to `artifacts/synthetic_demo/trace.json`.

## Project Structure

- frontend/: User-facing web application
- backend/: API and reasoning services
- ml/: Model training and evaluation
- data/: Dataset and synthetic documents
- contracts/: Shared API schemas
- artifacts/: Generated model and experiment outputs
- reports/: Research results
- docs/: Technical documentation

## Important

This is a research prototype and decision-support
system, not an official reimbursement approval service.

## License

License will be selected before the first public release.
