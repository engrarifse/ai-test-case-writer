"""How good are the test cases? This is only possible here, because the devices have planted bugs and the right software is known.

A case that fails with the right software is wrong. A bug is found if a right case fails with it.
"""
import json

from devices.software import DEVICES

from .checks import gaps
from .device import ROOT, by_hand, count, load, play
from .limits import unclear
from .writer import write


def score(device, cases):
    """cases: [(requirement, case)]"""
    right = [c for _, c in cases if play(device, c) is None]
    testable = {r: t for r, t in device.requirements.items() if not unclear(device, t)}
    return {"cases": len(cases), "wrong": len(cases) - len(right), "bugs": sum(any(play(device, c, b) for c in right) for b in DEVICES[device.name].BUGS), "all_bugs": len(DEVICES[device.name].BUGS),
            "complete": sum(not gaps(device, t, [c for q, c in cases if q == r]) for r, t in testable.items()), "testable": len(testable)}


def add(parts):
    return {k: sum(p[k] for p in parts) for k in parts[0]}


def second_look_score(device, results):
    """Does the second look warn about the wrong cases, and only about them?"""
    drafts = [(play(device, d.case) is not None, bool(d.doubts)) for r in results for d in r.drafts]
    return {"wrong": sum(w for w, _ in drafts), "wrong_seen": sum(w and s for w, s in drafts), "right": sum(not w for w, _ in drafts), "right_warned": sum(s and not w for w, s in drafts)}


def evaluate(model, names, say=print):
    rows, looks = {"by hand": [], "AI, first answer": [], "AI with checks": []}, []
    for name in names:
        device, results = load(name), []
        for requirement, text in device.requirements.items():
            result = write(device, requirement, text, model)
            results.append(result)
            say(f"{requirement}: " + (f"{count(len(result.drafts), 'case')}, {count(len(result.gaps), 'gap')} left" if not result.questions else "not clear, goes back to the author"))
        drafts = [d for r in results for d in r.drafts]
        rows["by hand"].append(score(device, by_hand(name)))
        rows["AI, first answer"].append(score(device, [(d.requirement, d.case) for d in drafts if d.round == 0]))
        rows["AI with checks"].append(score(device, [(d.requirement, d.case) for d in drafts]))
        looks.append(second_look_score(device, results))
    return {"model": model.name, "devices": list(names), "rows": {k: add(v) for k, v in rows.items()}, "each": {n: {k: v[i] for k, v in rows.items()} for i, n in enumerate(names)}, "second_look": add(looks), "minutes": round(model.seconds / 60, 1)}


def table(result):
    lines = ["| Test cases | Number | Wrong | Bugs found | Requirements without a gap |", "|---|---|---|---|---|"]
    for name, r in result["rows"].items():
        lines.append(f"| {name} | {r['cases']} | {r['wrong']} | {r['bugs']} of {r['all_bugs']} | {r['complete']} of {r['testable']} |")
    if len(result["devices"]) > 1:
        lines += ["", "| Bugs found | " + " | ".join(result["devices"]) + " |", "|---" * (len(result["devices"]) + 1) + "|"]
        lines += [f"| {name} | " + " | ".join(f"{r[name]['bugs']} of {r[name]['all_bugs']}" for r in result["each"].values()) + " |" for name in result["rows"]]
    s = result["second_look"]
    if result["model"] == "demo":
        lines.append("\nThese are prepared answers and not a real model. They only show how the measurement works.")
    return "\n".join([*lines, "", f"The second look warned about {s['wrong_seen']} of {s['wrong']} wrong cases, and about {s['right_warned']} of {s['right']} right ones.", f"Model {result['model']}, devices {', '.join(result['devices'])}, {result['minutes']} minutes for the answers."])


def save(result, name):
    folder = ROOT / "results"
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    (folder / f"{name}.md").write_text(table(result) + "\n", encoding="utf-8")
