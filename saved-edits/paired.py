"""Check the exported 97 LibreOffice trials. Run from the unpacked directory."""
import json
from pathlib import Path
from collections import Counter, defaultdict
from xml.etree import ElementTree as ET
from zipfile import ZipFile

def ns(s):
    return "{urn:oasis:names:tc:opendocument:xmlns:" + s + ":1.0}"


def values(xml, app):
    tree = ET.fromstring(xml)
    if app == "writer":
        return ["".join(z.itertext()) for z in tree.iter(ns("text") + "p")]
    T = ns("table")
    O = ns("office")
    vals = {}
    formulas = {}
    for sh in tree.iter(T + "table"):
        i = 1
        for line in sh.iter(T + "table-row"):
            col = 0
            for cell in line.findall(T + "table-cell"):
                typ = cell.get(O + "value-type")
                if typ:
                    k = f"{sh.get(T + 'name')}.{chr(65 + col)}{i}"
                    assert k not in vals
                    vals[k] = (
                        float(cell.get(O + "value"))
                        if typ == "float"
                        else "".join(
                            "".join(v.itertext()) for v in cell.iter(ns("text") + "p")
                        )
                    )
                    if cell.get(T + "formula"):
                        formulas[k] = cell.get(T + "formula")
                col += int(cell.get(T + "number-columns-repeated", "1"))
            i += int(line.get(T + "number-rows-repeated", "1"))
    return [vals, formulas]


def check():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    meta = json.loads(Path("acceptance/receipts.json").read_text())
    pairs = defaultdict(dict)
    counts = Counter()
    with ZipFile("paired.zip") as archive:
        jobs = json.loads(archive.read("jobs.json"))
        assert len(jobs) == 97 and len(archive.namelist()) == 195
        for name, job in jobs.items():
            key, task, arm = job["key"], job["id"], job["arm"]
            app = meta["tasks"][task]["app"]
            start = values(Path("acceptance/xml", task + ".xml").read_bytes(), app)
            goal = meta["tasks"][task]["expected"]
            archived = values(Path("acceptance/xml", key + ".xml").read_bytes(), app)
            batch = meta["attempts"][key]
            assert batch["id"] == task
            actions = batch["actions"].copy()
            if arm == "intact":
                keyname = job["pair"].split("-")[-1]
                assert keyname in ("return", "enter")
                actions.append(dict(action="key_press", key=keyname, target={"focused": True},
                                    presses=1, interval_ms=0))
            assert actions == job["actions"]
            results = []
            for t in ("first", "second"):
                result = values(archive.read(f"{name}/{t}.xml"), app)
                results.append(result)
                verdict = "exact" if result == goal else "unchanged" if result == start else "wrong"
                counts[arm, t, verdict] += 1
            if arm == "control":
                assert archived == goal
            else:
                if arm == "prefix":
                    assert results[0] == archived
                assert arm not in pairs[job["pair"]]
                pairs[job["pair"]][arm] = (key, results)
    assert len(pairs) == 42
    for pair in pairs.values():
        assert pair["prefix"][0] == pair["intact"][0]
    for t, label in enumerate(("first", "second")):
        diffs = sum(p["prefix"][1][t] != p["intact"][1][t] for p in pairs.values())
        print(label, "different contents", diffs)
        assert diffs == [9, 15][t]
        for arm, expected in (("control", (13, 0, 0)), ("prefix", (0, 42, 0)), ("intact", (0, 41, 1))):
            actual = tuple(counts[arm, label, k] for k in ("exact", "wrong", "unchanged"))
            print(arm, "exact, wrong, unchanged", actual)
            assert actual == expected


if __name__ == "__main__":
    check()
