import json
import time

from support import Lab

lab = Lab(8768)
try:
    items = lab.playlist()
    page = lab.tv
    session = page.context.new_cdp_session(page)
    page.wait_for_selector(f'img[src^="/media/{items[0]}?"]')
    start = time.monotonic()
    last = None
    switches = errors = 0
    samples = []
    last_change = start
    while True:
        page.wait_for_timeout(500)
        now = time.monotonic()
        current, fault, count = page.evaluate(
            "[active?.item.id,fault,document.querySelectorAll('img,video').length]"
        )
        if current != last:
            if last and current != items[(items.index(last) + 1) % 3]:
                errors += 1
            switches += 1
            last_change = now
            last = current
        if fault or count > 2 or now - last_change > 12:
            errors += 1
        if not samples or now - start - samples[-1]["seconds"] >= 60 or now - start >= 1800:
            session.send("HeapProfiler.collectGarbage")
            heap = session.send("Runtime.getHeapUsage")
            sample = dict(
                seconds=round(now - start, 2),
                switches=switches,
                errors=errors,
                heap=heap["usedSize"],
                nodes=session.send("Memory.getDOMCounters")["nodes"],
            )
            samples.append(sample)
            print(json.dumps(sample), flush=True)
            (lab.data / "samples.json").write_text(json.dumps(samples, indent=2))
        if now - start >= 1800:
            break
    assert not errors and switches > 300
finally:
    lab.close()
