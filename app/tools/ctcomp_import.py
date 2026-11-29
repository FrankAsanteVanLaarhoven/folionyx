"""Install an HMRC CT computational taxonomy package (e.g. CT2025-v1.0.0.zip) so Folionyx can tag computations for
accounting periods it covers.

  python3 app/tools/ctcomp_import.py CT2025-v1.0.0.zip --from 2026-04-01 [--to YYYY-MM-DD]

--from/--to are the accounting-period END dates HMRC accepts the taxonomy for, from GOV.UK 'Taxonomies accepted by HMRC'
(CT2025: periods ending after 31 March 2026, end date 'to be advised'). The zip is copied to app/folionyx/data/ctcomp/ and a
concept manifest is written next to it; check the result with the Filings page validator and Arelle before filing.
"""
import argparse
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from folionyx.hmrc import ct600  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("zip")
ap.add_argument("--from", dest="frm", required=True, help="first accepted accounting-period end date (YYYY-MM-DD)")
ap.add_argument("--to", dest="to", default=None)
a = ap.parse_args()
dest = os.path.join(ct600.CTCOMP_DIR, os.path.basename(a.zip))
if os.path.abspath(a.zip) != os.path.abspath(dest):
    shutil.copyfile(a.zip, dest)
r = ct600.install_taxonomy(dest, a.frm, a.to)
print("Installed %(concepts)d concepts, namespace %(namespace)s, entry point %(entry_point)s -> %(manifest)s" % r)
