"""Finds numbers and unclear words in a requirement with simple rules. No AI is needed for this, and it never guesses."""
import re

VAGUE = ("quickly", "fast enough", "slowly", "comfortable", "safe", "user friendly", "easy", "appropriate", "suitable", "sufficient", "if possible", "as soon as possible", "normally", "usually", "etc", "robust", "reliable", "good")
OVER, UNDER = r"(?:more than|above|over|greater than|higher than)", r"(?:less than|below|under|lower than)"
LEAST, MOST = r"(?:at least|from)", r"(?:at most|up to)"
NUMBER = r"(\d+)\s*"


def to_ms(number, unit):
    return round(float(number) * (1000 if unit == "s" else 1))


def times(text):
    """{"react": latest reaction, "after": it must not happen before, "hold": it must last at least so long}, each in ms or missing."""
    out = {}
    for key, pattern in (("react", r"within (\d+(?:\.\d+)?) (ms|s)\b"), ("react", r"after (\d+(?:\.\d+)?) (ms|s) at the latest"), ("after", r"for longer than (\d+(?:\.\d+)?) (ms|s)\b"), ("hold", r"for at least (\d+(?:\.\d+)?) (ms|s)\b")):
        if key not in out and (m := re.search(pattern, text)):
            out[key] = to_ms(*m.groups())
    return out


def limits(device, text):
    """({input: values that must be tested}, [numbers that a person must look at])"""
    values, open_points = {}, []
    units = {}
    for name, rule in device.inputs.items():
        if "unit" in rule:
            units.setdefault(rule["unit"], []).append(name)
    for unit, names in units.items():
        u = re.escape(unit) + r"(?![\w/])"
        found = [(int(a), int(b), "between") for a, b in re.findall(rf"from {NUMBER}to {NUMBER}{u}", text)]
        rest = re.sub(rf"from {NUMBER}to {NUMBER}{u}", "", text)
        for word, side in ((OVER, 1), (UNDER, -1), (LEAST, -1), (MOST, 1)):
            found += [(int(n), side, "limit") for n in re.findall(rf"{word} {NUMBER}{u}", rest)]
            rest = re.sub(rf"{word} {NUMBER}{u}", "", rest)
        found += [(int(n), 0, "value") for n in re.findall(rf"{NUMBER}{u}", rest)]
        for first, second, kind in found:
            if len(names) > 1:       # two inputs with the same unit. If the text names just one of them with its full name, it is this one
                named = [n for n in names if "_" in n and n.replace("_", " ") in text.lower()]
                relative = re.search(rf"{NUMBER}{u} (?:faster|slower|higher|lower|more|less|above|below)", text)
                if relative or len(named) != 1:
                    open_points.append(f"{first} {unit} compares {' and '.join(names)}")
                    continue
            name = named[0] if len(names) > 1 else names[0]
            need = {first - 1, first, second, second + 1} if kind == "between" else {first, first + second}
            rule = device.inputs[name]
            values.setdefault(name, set()).update(v for v in need if rule["min"] <= v <= rule["max"])
    return {k: sorted(v) for k, v in values.items()}, open_points


def unclear(device, text):
    """Why a requirement cannot be tested as it is written. Such a requirement goes back to its author and not to the AI."""
    lower, out = text.lower(), []
    words = [w for w in VAGUE if re.search(rf"\b{re.escape(w)}\b", lower)]
    if words:
        out.append(f"What does {' and '.join(words)} mean? Please write a number that can be measured.")
    if not any(re.search(rf"\b{re.escape(n)}\b", lower) for n in device.outputs):
        out.append(f"What must happen at the output? The device has: {', '.join(device.outputs)}.")
    return out
