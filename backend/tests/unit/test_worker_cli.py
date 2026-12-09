import pytest

from backend.worker import build_parser


def test_worker_cli_accepts_once_and_bounded_modes():
    parser = build_parser()
    assert parser.parse_args(["--once"]).once is True
    bounded = parser.parse_args(["--max-jobs", "4", "--poll-interval", "0.5"])
    assert bounded.max_jobs == 4
    assert bounded.poll_interval == 0.5


def test_worker_cli_rejects_unknown_arguments():
    parser = build_parser()
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["--silent"])
    assert exc.value.code == 2
