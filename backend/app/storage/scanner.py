from pathlib import Path
from typing import Literal, Protocol

ScanStatus = Literal["not_scanned", "clean", "threat_detected", "scan_failed"]


class MalwareScanner(Protocol):
    def scan(self, path: Path) -> ScanStatus: ...


class UnconfiguredMalwareScanner:
    def scan(self, path: Path) -> ScanStatus:
        return "not_scanned"