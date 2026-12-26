"""python -m assistant check window                    looks for unclear requirements, without AI
python -m assistant write window                    writes test cases with prepared answers, no model needed
python -m assistant write window --model NAME       writes them with a model in Ollama
python -m assistant review window --person NAME     a person approves or refuses each case
python -m assistant run window [--bug NAME]         runs the approved cases
python -m assistant export window                   approved cases as CSV and as Gherkin
python -m assistant evaluate --model NAME           measures how good the model is
"""
import argparse
import csv
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from devices.software import DEVICES

from . import approval, evaluate, report
from .device import ROOT, count, load, play
from .limits import limits, unclear
from .model import Model, ModelError
from .writer import as_data, write

WORK = ROOT / "work"


def files(name):
    return {"drafts": WORK / f"{name}.json", "page": WORK / f"{name}.html", "approved": WORK / f"{name}-approved.yaml", "junit": WORK / f"{name}-junit.xml", "csv": WORK / f"{name}.csv", "feature": WORK / f"{name}.feature"}


def make_page(device, f):
    data = json.loads(f["drafts"].read_text(encoding="utf-8"))
    known = {d["mark"]: approval.state(device, d) for d in approval.read(f["approved"])}
    states = {d["id"]: known.get(approval.mark(r["text"], d["case"])) for r in data["results"] for d in r["drafts"]}
    f["page"].write_text(report.html(device, data["results"], data["model"], states), encoding="utf-8")
    return data, states


def check(device, args, f):
    for name, text in device.requirements.items():
        questions, (values, look) = unclear(device, text), limits(device, text)
        found = "; ".join([f"{k} at {', '.join(map(str, v))}" for k, v in values.items()] + look)
        print(f"{name}: " + (" ".join(questions) if questions else f"clear. {'Limits: ' + found if found else 'No limits found'}"))
    return 0


def write_cases(device, args, f):
    if args.model == "demo" and device.name != "window":
        print("Prepared answers are only there for window. For this device give a model, for example --model qwen2.5:1.5b")
        return 1
    model, results = Model(args.model, args.url), []
    for name, text in device.requirements.items():
        result = write(device, name, text, model)
        results.append(as_data(result))
        doubts = sum(bool(d.doubts) for d in result.drafts)
        print(f"{name}: " + ("not clear, goes back to the author" if result.questions else count(len(result.drafts), "case") + (f", look closely at {doubts}" if doubts else "") + (f", {count(len(result.gaps), 'gap')} left" if result.gaps else "")), flush=True)
    WORK.mkdir(exist_ok=True)
    f["drafts"].write_text(json.dumps({"model": args.model, "results": results}, indent=1), encoding="utf-8")
    make_page(device, f)
    print(f"Nothing is approved yet. Page: work/{device.name}.html")
    return 0


def review(device, args, f, ask=input):
    if not f["drafts"].exists():
        print(f"There are no test cases yet. First: python -m assistant write {device.name}")
        return 1
    data, states = make_page(device, f)
    if args.again and args.again not in states:
        print(f"There is no test case {args.again}")
        return 2
    for r in data["results"]:
        waiting = [d for d in r["drafts"] if d["id"] == args.again or not args.again and states[d["id"]] not in ("approved", "refused")]
        if waiting:
            print(f"\n{r['requirement']}: {r['text']}")
        for d in waiting:
            print(f"\n  {d['id']}  {d['case']['title']}")
            for s in d["case"]["steps"]:
                print(f"    set {s['set'] or 'nothing'}, wait {s['wait_ms']} ms, expect {s['expect'] or 'nothing'}")
            for doubt in d["doubts"]:
                print(f"    LOOK CLOSELY: {doubt}")
            answer = ""
            while answer not in ("y", "n", "s", "q"):
                answer = ask("  approve? y = yes, n = no, s = later, q = stop: ").strip().lower()
            if answer == "q":
                make_page(device, f)
                return 0
            if answer in "yn":
                approval.decide(f["approved"], d, r["text"], answer == "y", args.person, "" if answer == "y" else ask("  why not? "))
    make_page(device, f)
    print(f"\n{len(approval.approved(device, f['approved']))} test cases are approved")
    return 0


def ready(device, f):
    decisions = approval.read(f["approved"])
    old = [d["id"] for d in decisions if approval.state(device, d) == "old"]
    if old:
        print(f"Changed after the approval, so they do not count: {', '.join(old)}")
    cases = [d for d in decisions if approval.state(device, d) == "approved"]
    if not cases:
        print(f"No test case is approved. First: python -m assistant review {device.name} --person YOUR_NAME")
    return cases


def run(device, args, f):
    if args.bug and args.bug not in DEVICES[device.name].BUGS:
        print(f"There is no bug {args.bug}. There are: {', '.join(DEVICES[device.name].BUGS)}")
        return 2
    cases = ready(device, f)
    if not cases:
        return 1
    suite, bad = ET.Element("testsuite", name=device.name, tests=str(len(cases))), 0
    for d in cases:
        item, problem = ET.SubElement(suite, "testcase", classname=d["requirement"], name=f"{d['id']} {d['case']['title']}"), play(device, d["case"], args.bug)
        if problem:
            bad += 1
            ET.SubElement(item, "failure", message=problem)
            print(f"{d['id']}  {d['case']['title']}\n    {problem}")
    suite.set("failures", str(bad))
    ET.ElementTree(suite).write(f["junit"], encoding="utf-8", xml_declaration=True)
    print(f"{len(cases) - bad} of {len(cases)} approved test cases passed")
    return 1 if bad else 0


def words(values):
    return " and ".join(f"{k} is {v}" for k, v in values.items())


def export(device, args, f):
    cases = ready(device, f)
    if not cases:
        return 1
    with f["csv"].open("w", newline="", encoding="utf-8-sig") as out:        # so Excel shows all letters
        sheet = csv.writer(out)
        sheet.writerow(["Test case", "Requirement", "Title", "Step", "Action", "Expected result", "Approved by", "Day"])
        for d in cases:
            title = d["case"]["title"]
            for n, s in enumerate(d["case"]["steps"], 1):
                sheet.writerow([d["id"], d["requirement"], "'" + title if title[:1] in "=+-@" else title, n, f"Set {words(s['set']) or 'nothing'}, wait {s['wait_ms']} ms", words(s["expect"]), d["person"], d["day"]])
    lines = [f"Feature: {device.title}"]
    for d in cases:
        lines += ["", f"  @{d['requirement']}", f"  Scenario: {d['id']} {' '.join(d['case']['title'].split())}"]
        for s in d["case"]["steps"]:
            lines += [f"    When {words(s['set'])}"] if s["set"] else []
            lines += [f"    And {s['wait_ms']} ms pass" if s["set"] else f"    When {s['wait_ms']} ms pass"] + ([f"    Then {words(s['expect'])}"] if s["expect"] else [])
    f["feature"].write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(cases)} test cases in work/{device.name}.csv and work/{device.name}.feature")
    return 0


def main(arguments=None):
    parser = argparse.ArgumentParser(prog="python -m assistant", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parts = parser.add_subparsers(dest="what", required=True)
    for name in ("check", "write", "review", "run", "export"):
        p = parts.add_parser(name)
        p.add_argument("device", choices=list(DEVICES))
        if name == "review":
            p.add_argument("--person", required=True, help="who approves the test cases")
            p.add_argument("--again", help="decide again about one case, for example WIN-6-2")
        if name == "run":
            p.add_argument("--bug")
        if name == "write":
            p.add_argument("--model", default="demo")
            p.add_argument("--url", help="a service with the OpenAI format. Without it: Ollama on this computer")
    p = parts.add_parser("evaluate")
    p.add_argument("--model", required=True)
    p.add_argument("--url")
    p.add_argument("--device", choices=list(DEVICES), help="only one device")
    args = parser.parse_args(arguments)
    try:
        if args.what == "evaluate":
            names = [args.device] if args.device else ["window"] if args.model == "demo" else list(DEVICES)
            model = Model(args.model, args.url)
            result = evaluate.evaluate(model, names, lambda t: print(t, flush=True))
            evaluate.save(result, Path(model.file).stem + (f"-{args.device}" if args.device else ""))
            print("\n" + evaluate.table(result))
            return 0
        device = load(args.device)
        return {"check": check, "write": write_cases, "review": review, "run": run, "export": export}[args.what](device, args, files(args.device))
    except ModelError as error:
        print(error)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. All answers and decisions until now are saved.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
