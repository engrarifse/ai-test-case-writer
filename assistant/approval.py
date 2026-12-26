"""Only a person can approve a test case. The approval is for exactly this case and exactly this text of the requirement."""
import hashlib
import json
from datetime import date

import yaml


def mark(text, case):
    return hashlib.sha256(json.dumps([text, case], sort_keys=True).encode()).hexdigest()[:16]


def read(file):
    return (yaml.safe_load(file.read_text(encoding="utf-8")) or []) if file.exists() else []


def save(file, decisions):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(yaml.safe_dump(decisions, sort_keys=False, allow_unicode=True, width=200), encoding="utf-8")


def decide(file, draft, text, approved, person, reason=""):
    if not person.strip():
        raise ValueError("An approval needs the name of a person")
    decisions = [d for d in read(file) if d["mark"] != mark(text, draft["case"])]
    decisions.append({"id": draft["id"], "requirement": draft["requirement"], "approved": approved, "person": person.strip(), "day": date.today().isoformat(), "reason": reason, "mark": mark(text, draft["case"]), "case": draft["case"]})
    save(file, decisions)


def state(device, decision):
    """approved, refused, or old. Old means that the case or the requirement is different now, so a person must look again."""
    text = device.requirements.get(decision["requirement"], "")
    if decision["mark"] != mark(text, decision["case"]):
        return "old"
    return "approved" if decision["approved"] is True else "refused"


def approved(device, file):
    return [d for d in read(file) if state(device, d) == "approved"]
