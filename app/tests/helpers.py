import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)
FIX = os.path.join(HERE, "fixtures")

from folionyx.ledger import Ledger  # noqa: E402

WHO = "EXAMPLE Tester"


def fixture(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


class Books:
    """Temporary client folder with initialised books."""
    def __init__(self, coa="frs102", fy="2026-04-01", company=None):
        self.dir = tempfile.mkdtemp(prefix="folionyx-test-")
        self.led = Ledger(self.dir, create=True)
        self.led.initialise(coa, fy, WHO, company or {"company_name": "EXAMPLE Test Ltd", "company_number": "00000001", "principal_activity": "EXAMPLE"})

    def close(self):
        self.led.close()
        shutil.rmtree(self.dir, ignore_errors=True)
