"""Run the earlier approved hook, unchanged, on tester 1's cases, for a fair comparison. Made-up data only."""

import concurrent.futures
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
RUN = Path(__file__).parent.parent / "run" / "work"
sys.path.insert(0, str(RUN))
sys.argv = [sys.argv[0], "1"]
import fuzz as f  # noqa: E402

cases = [json.loads(line) for line in (Path(__file__).parent / "cases-breaker.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    def one(case):
        code, errors = f.files({"a.txt": case["text"] + "\n"})(f.t.Repo(Path(tmp, case["id"])))
        assert code == 0 and "files:" in errors or code != 0, "hook printed nothing"
        return case, "FAIL" if code else "ok"
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results = list(pool.map(one, cases))
tally = {}
for case, got in results:
    key = (case["req"][0], case["expect"], got == case["expect"])
    tally[key] = tally.get(key, 0) + 1
for key in sorted(tally):
    print(key, tally[key])
