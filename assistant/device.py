"""Reads a device, checks the form of a test case and plays it."""
from dataclasses import dataclass
from pathlib import Path

import yaml

from devices.software import CYCLE, DEVICES

ROOT = Path(__file__).parent.parent
LONGEST = 10_000     # ms


@dataclass(frozen=True)
class Device:
    name: str
    title: str
    about: str
    inputs: dict
    outputs: dict
    requirements: dict


def count(number, thing):
    return f"{number} {thing}{'' if number == 1 else 's'}"


def load(name):
    if name not in DEVICES:
        raise SystemExit(f"There is no device {name}. There are: {', '.join(DEVICES)}")
    return Device(name=name, **yaml.safe_load((ROOT / "devices" / f"{name}.yaml").read_text(encoding="utf-8")))


def by_hand(name):
    """[(requirement, case)]"""
    return [(r, c) for r, cases in yaml.safe_load((ROOT / "devices" / "by_hand" / f"{name}.yaml").read_text(encoding="utf-8")).items() for c in cases]


def wrong_value(signal, rule, value):
    if "values" in rule:
        return None if value in rule["values"] else f"{signal} can be {', '.join(rule['values'])}, and not {value}"
    if isinstance(value, bool) or not isinstance(value, int):
        return f"{signal} must be a whole number, and not {value}"
    return None if rule["min"] <= value <= rule["max"] else f"{signal} goes from {rule['min']} to {rule['max']}, and not to {value}"


def form_errors(device, case):
    """Everything that is wrong with the form of a case, in plain words. This never says if the case makes sense."""
    if not isinstance(case, dict) or set(case) != {"title", "steps"} or not isinstance(case.get("title"), str) or not case["title"].strip():
        return ["a case needs a title and steps, and nothing else"]
    if not isinstance(case["steps"], list) or not 1 <= len(case["steps"]) <= 8:
        return ["a case needs 1 to 8 steps"]
    out, checks = [], 0
    for n, step in enumerate(case["steps"], 1):
        if not isinstance(step, dict) or set(step) != {"set", "wait_ms", "expect"} or not isinstance(step["set"], dict) or not isinstance(step["expect"], dict):
            out.append(f"step {n}: needs set, wait_ms and expect")
            continue
        for part, rules in (("set", device.inputs), ("expect", device.outputs)):
            for signal, value in step[part].items():
                problem = wrong_value(signal, rules[signal], value) if signal in rules else f"{signal} is not an {'input' if part == 'set' else 'output'}"
                if problem:
                    out.append(f"step {n}: {problem}")
        wait = step["wait_ms"]
        if isinstance(wait, bool) or not isinstance(wait, int) or not CYCLE <= wait <= LONGEST or wait % CYCLE:
            out.append(f"step {n}: wait_ms must be from {CYCLE} to {LONGEST} in steps of {CYCLE}")
        checks += len(step["expect"])
    return out if checks or out else ["the case checks nothing"]


def short(device, case):
    """The same case without inputs that do not change. Models often write all inputs in every step, and then nobody sees what matters."""
    now, steps = {k: v["start"] for k, v in device.inputs.items()}, []
    for step in case["steps"]:
        steps.append({**step, "set": {k: v for k, v in step["set"].items() if now[k] != v}})
        now.update(step["set"])
    return {"title": " ".join(case["title"].split()), "steps": steps}


def play(device, case, bug=None):
    """None if the software does what the case expects, or a text that says what is different."""
    software, inputs, now = DEVICES[device.name](bug), {k: v["start"] for k, v in device.inputs.items()}, 0
    for _ in range(10):                      # the device is on for 100 ms before the case begins
        software.step(inputs)
    for n, step in enumerate(case["steps"], 1):
        inputs = {**inputs, **step["set"]}
        for _ in range(step["wait_ms"] // CYCLE):
            real = software.step(inputs)
        now += step["wait_ms"]
        for signal, value in step["expect"].items():
            if real[signal] != value:
                return f"step {n}, after {now} ms: {signal} is {real[signal]}, and the case expects {value}"
    return None
