import argparse
import logging
import signal
import threading
import time

from backend.app.core.config import get_settings
from backend.app.db.session import build_session_factory
from backend.app.services.reasoning.worker import lease_and_process_one


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the RuleTrace reasoning worker.")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll-interval", type=float, default=2.0)
    parser.add_argument("--max-jobs", type=int, default=None)
    args = parser.parse_args(argv)
    if args.poll_interval <= 0:
        parser.error("--poll-interval must be positive.")
    if args.max_jobs is not None and args.max_jobs <= 0:
        parser.error("--max-jobs must be positive.")

    engine = None
    try:
        settings = get_settings()
        logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
        engine, factory = build_session_factory(settings)
        stop = threading.Event()
        signal.signal(signal.SIGINT, lambda _signum, _frame: stop.set())
        signal.signal(signal.SIGTERM, lambda _signum, _frame: stop.set())
        processed = 0
        while not stop.is_set():
            with factory() as session:
                run = lease_and_process_one(session)
                if run is not None:
                    processed += 1
            if args.once or (args.max_jobs is not None and processed >= args.max_jobs):
                break
            time.sleep(args.poll_interval)
        print(f"RuleTrace reasoning worker stopped; processed {processed} run(s).", flush=True)
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).error("reasoning_worker_startup_failed exception_type=%s", type(exc).__name__)
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
