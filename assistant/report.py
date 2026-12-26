"""The page for the person who approves the test cases. One file, no internet."""
from html import escape

STYLE = """:root{--ink:#17232b;--soft:#5a6a74;--line:#d3dce1;--ok:#1d6f4f;--bad:#a32a1a;--look:#8a5a00;--lookbg:#fff5dc;--badbg:#fdece8;--page:#fff}
@media(prefers-color-scheme:dark){:root{--ink:#e6edf1;--soft:#9fb0ba;--line:#33424b;--ok:#6fd0a4;--bad:#ff9b8a;--look:#f0c050;--lookbg:#33290f;--badbg:#3a1c17;--page:#10181d}}
body{font:16px/1.5 system-ui,sans-serif;color:var(--ink);background:var(--page);max-width:940px;margin:2rem auto;padding:0 1rem}h1{margin-bottom:.2rem}h2{margin:2.2rem 0 .2rem;font-size:1.25rem}.soft{color:var(--soft)}
.case{border-left:4px solid var(--line);padding:.1rem 0 .1rem 1rem;margin:1rem 0}.case.look{border-color:var(--look)}.case.approved{border-color:var(--ok)}.case.refused{border-color:var(--bad)}
table{border-collapse:collapse;margin:.4rem 0}td,th{text-align:left;padding:.2rem 1.4rem .2rem 0;border-bottom:1px solid var(--line);vertical-align:top}th{font-weight:600;color:var(--soft)}
.note{background:var(--lookbg);padding:.4rem .8rem;margin:.4rem 0}.question{background:var(--badbg);padding:.4rem .8rem;margin:.4rem 0}.wide{overflow-x:auto}"""


def pairs(values):
    return escape(", ".join(f"{k} = {v}" for k, v in values.items())) or "<span class='soft'>nothing</span>"


def one_case(draft, state):
    rows = "".join(f"<tr><td>{pairs(s['set'])}</td><td>{s['wait_ms']} ms</td><td>{pairs(s['expect'])}</td></tr>" for s in draft["case"]["steps"])
    notes = "".join(f"<div class='note'>Look closely: {escape(d)}</div>" for d in draft["doubts"])
    word = {"approved": "approved", "refused": "refused"}.get(state, "waits for a person")
    kind = state if state in ("approved", "refused") else "look" if draft["doubts"] else ""
    later = f" It came in round {draft['round'] + 1}, after the rules found a gap." if draft["round"] else ""
    return (f"<div class='case {kind}'><strong>{escape(draft['id'])}: {escape(draft['case']['title'])}</strong><br><span class='soft'>{word}.{later}</span>{notes}"
            f"<div class='wide'><table><tr><th>Set</th><th>Wait</th><th>Expect</th></tr>{rows}</table></div></div>")


def html(device, results, model, states):
    drafts = [d for r in results for d in r["drafts"]]
    doubtful, unclear = sum(bool(d["doubts"]) for d in drafts), sum(bool(r["questions"]) for r in results)
    out = [f"<!DOCTYPE html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>Test cases for {escape(device.title)}</title><style>{STYLE}</style><h1>{escape(device.title)}</h1>"
           f"<p class='soft'>{len(results)} requirements, {len(drafts)} test cases from the model {escape(model)}. Look closely at {doubtful} of them. {unclear} {'requirement is' if unclear == 1 else 'requirements are'} not clear enough for a test.</p>"]
    for r in results:
        out.append(f"<h2>{escape(r['requirement'])}</h2><p>{escape(r['text'])}</p>")
        out += [f"<div class='question'>Question for the author: {escape(q)}</div>" for q in r["questions"]]
        out += [f"<div class='note'>Still missing: {escape(g)}</div>" for g in r["gaps"]] if not r["questions"] else []
        out += [f"<div class='note'>Please check yourself: {escape(p)}</div>" for p in r["look_at"]]
        out += [one_case(d, states.get(d["id"])) for d in r["drafts"]]
        if r["thrown_away"]:
            out.append("<details><summary>Thrown away: " + str(len(r["thrown_away"])) + "</summary><ul>" + "".join(f"<li>{escape('; '.join(t['why']))}</li>" for t in r["thrown_away"]) + "</ul></details>")
    return "\n".join(out) + "</html>"
