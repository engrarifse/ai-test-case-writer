"""Looks for gaps in the test cases of one requirement. Each check is a rule, so it gives the same answer each time."""
import json
import re

from .limits import limits, times


def states(device, case):
    """[(all inputs, ms since the last change, what is expected)] for each step"""
    now, since, out = {k: v["start"] for k, v in device.inputs.items()}, 0, []
    for step in case["steps"]:
        changed = {**now, **step["set"]} != now
        now = {**now, **step["set"]}
        since = step["wait_ms"] if changed else since + step["wait_ms"]
        out.append((now, since, step["expect"]))
    return out


def gaps(device, text, cases):
    """What is still missing: [text for the AI and for the person]"""
    out, checked = [], [s for c in cases for s in states(device, c) if s[2]]
    if not checked:
        return ["There is no test case yet."]
    for signal, values in limits(device, text)[0].items():
        for v in values:
            if not any(s[0][signal] == v for s in checked):
                out.append(f"No case checks the outputs while {signal} is exactly {v}.")
    t = times(text)
    if "react" in t and not any(max(0.5 * t["react"], t.get("after", 0)) <= since <= t["react"] and since > t.get("after", 0) for _, since, _ in checked):
        out.append(f"No case checks the outputs {t['react']} ms after a change, so a slow reaction is not found.")
    for key, word in (("after", "too early"), ("hold", "too short")):
        if key in t and not any(0.8 * t[key] <= since <= t[key] for _, since, _ in checked):
            out.append(f"No case checks the outputs {round(0.9 * t[key], -1):.0f} ms after a change, so a reaction that is {word} is not found.")
    seen = {name: {s[2][name] for s in checked if name in s[2]} for name in device.outputs}
    if not any(len(v) > 1 for v in seen.values()):
        same = " and ".join(f"{k} = {v}" for k, values in seen.items() for v in values)
        named = [f"{k} = {v}" for k, rule in device.outputs.items() for v in rule["values"] if v not in seen[k] and re.search(rf"\b{v}\b", text)]
        out.append(f"All cases expect the same: {same}. Add a case where the output is different." + (f" The requirement also names {', '.join(named)}." if named else "") + " For example leave out the reason that the requirement gives, and keep the other steps.")
    return out


def twins(cases):
    """Numbers of cases that do the same as an earlier one, and pairs that expect different things for the same steps."""
    same, against, known = [], [], {}
    for n, case in enumerate(cases):
        doing = json.dumps([[s["set"], s["wait_ms"]] for s in case["steps"]], sort_keys=True)
        wanted = [s["expect"] for s in case["steps"]]
        for m, other in known.setdefault(doing, []):
            if wanted == other:
                same.append(n)
                break
            if any(a[k] != b[k] for a, b in zip(wanted, other) for k in a.keys() & b.keys()):
                against.append((m, n))
        known[doing].append((n, wanted))
    return same, against
