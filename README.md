# AI test case writer

An AI writes test cases from requirements, rules look for gaps, and a person approves each case. It runs with a free language model on your own computer, so the requirements never leave it.

I build this project step by step with the help of AI tools.

![Page for the person who approves: a closed window has three test cases. One has a warning, because the second look of the AI gives another result. The last requirement goes back to its author with two questions](docs/page.png)

*The page for the person who approves. One case has a warning, and the requirement at the end is not clear enough for a test.*

## Why

A language model writes test cases fast, but some of them are wrong, and it forgets limits. If nobody checks this, a green test means nothing. So here the AI only writes, and three other things check it: rules, a second look, and a person.

## How it works

```mermaid
flowchart TD
  R[Requirement] --> U{Clear enough?}
  U -- no --> Q[Question to the author]
  U -- yes --> A[AI writes test cases]
  A --> F{Form correct?}
  F -- no --> T[Thrown away]
  F -- yes --> G{Gaps?}
  G -- yes, at most twice --> A
  G -- no, or after two rounds --> S[Second look: the AI answers again without the expected values]
  S --> P{Person approves?}
  P -- no --> N[Refused, with a reason]
  P -- yes --> X[Run, CSV, Gherkin]
```

| Check | What it finds | How |
|---|---|---|
| Clear enough | Words like quickly or comfortable, and no output | Rule |
| Form | Signals that do not exist, values out of range | JSON schema and rule |
| Limits | More than 100 N needs a case with 100 and one with 101 | Rule |
| Times | Within 100 ms, for longer than 2 s, for at least 1 s | Rule |
| Second look | Expected values that do not fit the requirement | AI |
| Approval | Everything else | Person |

An approval is only for this case and this text. If the requirement changes from 100 N to 80 N, the approval ends and a person must look again.

## The devices

An electric window, a speed limiter and an infusion pump. All three are invented. They have 20 requirements in normal English, and 3 of them are unclear on purpose. The software has 34 planted bugs, so I can measure how good the test cases are.

## Measure a model

```
ollama pull qwen2.5:1.5b
python -m assistant evaluate --model qwen2.5:1.5b
```

It compares three sets: my cases written by hand, the first answer of the AI, and the AI with all checks. It counts wrong cases, bugs found, and requirements without a gap. The result is saved in the folder `results`. My cases by hand find all 34 bugs.

Measured on my own PC with 16 GB memory and no key, all three devices:

| Test cases | Number | Wrong | Bugs found | Requirements without a gap |
|---|---|---|---|---|
| By hand | 32 | 0 | 34 of 34 | 17 of 17 |
| qwen2.5:1.5b, first answer | 35 | 23 | 6 of 34 | 8 of 17 |
| qwen2.5:1.5b, with checks | 52 | 36 | 6 of 34 | 15 of 17 |
| qwen2.5:7b, first answer | 27 | 10 | 8 of 34 | 6 of 17 |
| qwen2.5:7b, with checks | 40 | 19 | 13 of 34 | 16 of 17 |

| Second look | Wrong cases with a warning | Right cases with a warning | Time for all answers |
|---|---|---|---|
| qwen2.5:1.5b | 28 of 36 | 7 of 16 | 19 minutes |
| qwen2.5:7b | 14 of 19 | 11 of 21 | 65 minutes |

What I learn from this:

- Full coverage can hide bad test cases. With the small model, 15 of 17 requirements have no gap, but 36 of 52 cases are wrong.
- The rules help only if the model is good enough. With the 7b model they bring 5 more bugs, with the small one none.
- The second look finds about 3 of 4 wrong cases. It also warns about many right ones, so it can only tell a person where to look first.
- None of the two models can replace test cases written by hand. The best one finds 13 of 34 bugs.

The answers of both models are in the folder `answers`. A test calculates the tables again from them, without a model.

## Start (Windows)

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m pytest
python -m assistant write window
start work\window.html
```

This uses prepared answers, so you need no model. The answers have mistakes on purpose, to show the checks. With a real model add `--model qwen2.5:1.5b`.

```
python -m assistant check pump
python -m assistant review window --person "Your name"
python -m assistant review window --person "Your name" --again WIN-6-2
python -m assistant run window
python -m assistant run window --bug slow_turn
python -m assistant export window
```

## What went wrong

- The rules found gaps in my own test cases. For the child lock, all my cases expected that the motor stops. They would also pass if the motor never moves.
- The rule for unclear requirements also refused a good one, because the output was not named in it. I wrote the requirement again.
- The rule for slow reactions was too easy. Any quick check in a case was enough for it. Now the check must be near the limit.

- The first measurement was weak. With the small model qwen2.5:1.5b and the window, the first answer had 9 cases and found 3 of 11 bugs. After the gap rules there were 20 cases, but 8 of them were wrong, and they found no new bug. The answers showed why: the model set all inputs at once and never brought the window into motion first. It also did not hear why a case was thrown away. I changed the instructions, and for this I looked only at the window. It did not help the small model: it closed its gaps, but it found 2 of 11 bugs in the window and not 3. The 7b model finds 6 of 11 there, but only 2 of 11 for the limiter, which I had not looked at.

## Limits

- The devices are small. Real requirements are longer, and they depend on each other.
- The rules know simple sentences in English. If a limit compares two signals, the page asks the person to check it.
- With `--url` you can use another service. Then the requirements go to that service, so ask your company first.
- The second look uses the same model. It does not find a mistake that the model makes twice.
- The requirements and the planted bugs come from the same author, so the result for real projects can be different.
- A person can also approve a wrong case. A failed test shows only that software and test case do not agree.

## Author

Md Arifur Rahman, Erlangen, Germany. [github.com/engrarifse](https://github.com/engrarifse)
