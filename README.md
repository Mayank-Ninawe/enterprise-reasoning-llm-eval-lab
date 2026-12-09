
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

Phase 3 backend foundation is implemented. Phase 4 adds local asynchronous document processing, a PostgreSQL-backed job queue, per-page PDF OCR decisions, structured spreadsheet reading, and deterministic evidence-backed extraction. Policy retrieval, model reasoning, and reimbursement decisions are not implemented here. Actual OCR model inference and live PostgreSQL queue/migration verification depend on the local model files and dedicated PostgreSQL test configuration; see [Phase 4 local setup](docs/deployment/phase-4-local-setup.md) and [Phase 4 architecture](docs/architecture/phase-4-document-processing.md).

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
