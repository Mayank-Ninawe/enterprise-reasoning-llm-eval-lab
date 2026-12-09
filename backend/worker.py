import argparse
import logging
import signal
import sys
import threading

from backend.app.core.config import get_settings
from backend.app.db.session import build_session_factory
from backend.app.services.document_processing.worker import run_worker


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the RuleTrace document processing worker.")
    parser.add_argument("--once", action="store_true", help="Process at most one available job.")
    parser.add_argument("--poll-interval", type=float, default=None)
    parser.add_argument("--max-jobs", type=int, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.poll_interval is not None and args.poll_interval <= 0:
        parser.error("--poll-interval must be positive.")
    if args.max_jobs is not None and args.max_jobs <= 0:
        parser.error("--max-jobs must be positive.")
    if args.once and args.max_jobs is not None:
        parser.error("--once cannot be combined with --max-jobs.")

    engine = None
    try:
        settings = get_settings()
        logging.basicConfig(
            level=settings.log_level,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
        engine, factory = build_session_factory(settings)
        stop = threading.Event()
        signal.signal(signal.SIGINT, lambda _signum, _frame: stop.set())
        signal.signal(signal.SIGTERM, lambda _signum, _frame: stop.set())

        if args.once:
            mode = "one-job"
        elif args.max_jobs is not None:
            mode = f"bounded ({args.max_jobs} jobs maximum)"
        else:
            mode = "continuous"
        print(f"RuleTrace document worker starting in {mode} mode.", flush=True)

        processed = run_worker(
            factory,
            settings,
            once=args.once,
            poll_interval=args.poll_interval,
            maximum_jobs=args.max_jobs,
            stop_event=stop,
        )
        print(f"RuleTrace document worker stopped; processed {processed} job(s).", flush=True)
        return 0
    except KeyboardInterrupt:
        print("RuleTrace document worker interrupted; shutting down.", file=sys.stderr, flush=True)
        return 130
    except Exception as exc:  # noqa: BLE001 - CLI boundary must return a safe nonzero code.
        logging.getLogger(__name__).error(
            "document_worker_startup_failed exception_type=%s",
            type(exc).__name__,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
