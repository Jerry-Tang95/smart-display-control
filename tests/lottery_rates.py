"""Cover every possible percentile bucket and finite-pool boundary without sampling error."""
import os
import subprocess
import tempfile

from support import ROOT

CHECK = """
from collections import Counter
from unittest.mock import patch
import lottery

def enumerate_pool(config, stats, count, expected):
    def step(stop):
        assert stop == count
        return point
    totals = Counter()
    with patch("lottery.secrets.randbelow", step):
        for point in range(count):
            totals[lottery.pick(config, stats)] += 1
    assert dict(totals) == expected, totals

config = dict(mode="fixed", capacity=200,
              prizes=[dict(rate=n, stock=200) for n in [100,400,1500]])
start = dict(total=0, counts=[0,0,0])
almost_done = dict(total=197, counts=[2,7,29])
for stats in start, almost_done:
    enumerate_pool(config, stats, 10000, {0:100,1:400,2:1500,-1:8000})
tiny = dict(mode="fixed", capacity=1, prizes=[dict(rate=1,stock=1)])
enumerate_pool(tiny, dict(total=0, counts=[0]), 10000, {0:1,-1:9999})
print("Every 0.01 percent interval, stable independent odds and minimum nonzero rate PASS")
config["mode"] = "pool"
enumerate_pool(config, start, 200, {0:2,1:8,2:30,-1:160})
enumerate_pool(config, almost_done, 3, {1:1,2:1,-1:1})
enumerate_pool(config, dict(total=199,counts=[2,8,30]), 1, {-1:1})
enumerate_pool(config, dict(total=199,counts=[2,7,30]), 1, {1:1})
print("Every finite interval, empty prizes and both possible kinds of final slot PASS")
"""

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".test-lottery-rates-") as directory:
        subprocess.run(
            [str(ROOT / ".venv/Scripts/python.exe"), "-B", "-X", "utf8", "-c", CHECK],
            cwd=ROOT, check=True, env=dict(os.environ, DISPLAY_DATA=directory),
        )
