#!/usr/bin/env python3
# classify.py - Local video classifier for the video2blueprint pipeline.
# No AI, no network; pure heuristic scoring of transcript + metadata.
# Usage: classify.py TRANSCRIPT_PATH META_JSON OUT_JSON

import json
import re
import sys

AUTO = [
    (re.compile(r"\brun this\b|\brun the (?:command|script)\b|\bin your terminal\b|\bopen your terminal\b|\bcopy[- ]?paste\b|\btype this\b", re.I), 3),
    (re.compile(r"\bnpm install\b|\bpip install\b|\bapt install\b|\bbrew install\b|\bdnf install\b|\bdocker (?:run|build|compose)\b|\bgit clone\b|\bgit init\b|\bgit add\b|\bgit commit\b|\bkubectl\b|\bterraform\b|\bansible\b", re.I), 3),
    (re.compile(r"\bsetup\w*\b|\binstall\w*\b|\bdeploy\w*\b|\bconfigur\w*\b|\bautomat\w*\b|\bscaffold\w*\b|\binitiali\w*\b", re.I), 2),
    (re.compile(r"\bscript\w*\b|\bcommand line\b|\bcommand-line\b|\bcli\b|\bpipeline\b|\bworkflow\b|\bcron\b|\bapi\b|\bendpoint\b|\bconfig\b|\b\.bashrc\b|\b\.zshrc\b|\bmakefile\b", re.I), 2),
    (re.compile(r"\b(build|create|write|make|code|generate)\w* (?:a|an|the|your|our) (?:script|tool|app|cli|program|programme|automation)\b", re.I), 2),
]

CODING = [
    (re.compile(r"\bfunction\b|\bclass\b|\bmethod\b|\bvariable\b|\bconst\b|\blet\b|\bimport\b|\bexport\b|\bdef \b|\breturn\b|\bloop\b|\barray\b|\bobject\b|\bsyntax\b|\bcompiler\b|\bdebug\b|\bexception\b", re.I), 1),
    (re.compile(r"\bgit\b|\bgithub\b|\brepositor\w*\b|\bbranch\b|\bcommit\b|\bpull request\b|\bide\b|\beditor\b|\bvim\b|\bvscode\b", re.I), 1),
    (re.compile(r"\bcode\b|\bprogramming\b|\bcoding\b", re.I), 1),
]

LEARN = [
    (re.compile(r"\bwe(')?ll learn\b|\bin this (?:video|tutorial|lesson|guide|course)\b|\btoday we(')?re going to\b|\blet(')?s (?:learn|understand)\b", re.I), 2),
    (re.compile(r"\bunderstand\w*\b|\bconcept\w*\b|\bexplanation\b|\bbasics\b|\bfundamentals\b|\bintroduction\b|\boverview\b|\bbeginner\b|\bintermediate\b|\badvanced\b", re.I), 1),
    (re.compile(r"\bexplained\b|\btutorial\b|\bguide\b|\bcourse\b|\blesson\b", re.I), 1),
    (re.compile(r"\bwhat is\b|\bwhat are\b|\bhow it works\b|\bunder the hood\b|\bfor beginners\b|\bstep[ -]?by[ -]?step\b", re.I), 1),
]

TALK = [
    (re.compile(r"\binterview\b|\bdocumentary\b|\bpodcast\b|\bqa\b|\bq&a\b|\bama\b|\bpanel\b|\broundtable\b|\bconversation\b", re.I), 2),
    (re.compile(r"\bin my opinion\b|\bi think\b|\bi believe\b|\bmy journey\b|\bmy experience\b|\bif you ask me\b", re.I), 2),
    (re.compile(r"\bstory\b|\bhistory of\b|\bbehind the scenes\b", re.I), 1),
    (re.compile(r"\breview\b|\bcomparison\b|\bvs\.?\b|\bbetter than\b|\bshould you\b|\bis it worth\b", re.I), 1),
]

META_MULT = 1.5
TEMPLATES = {
    "automation": ".prompt.md",
    "unknown": ".prompt.md",
    "learning": ".prompt-learning.md",
    "talk": ".prompt-talk.md",
}


def hits(text, signals):
    weight = 0.0
    seen = []
    for rx, w in signals:
        found = rx.findall(text)
        if not found:
            continue
        weight += min(len(found), 5) * w
        seen.append(rx.pattern)
    return weight, seen


def main():
    if len(sys.argv) != 4:
        print("usage: classify.py TRANSCRIPT_PATH META_JSON OUT_JSON", file=sys.stderr)
        return 2
    tpath, mpath, outpath = sys.argv[1], sys.argv[2], sys.argv[3]

    body = ""
    try:
        with open(tpath, encoding="utf-8") as f:
            body = f.read()
    except OSError:
        pass
    body = re.sub(r"^---.*?---", "", body, count=1, flags=re.S)
    body = re.sub(r"\[\d{2}:\d{2}\]", " ", body)

    meta = {}
    try:
        with open(mpath, encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        pass

    title = str(meta.get("title") or "")
    description = str(meta.get("description") or "")
    tags = " ".join(meta.get("tags") or [])
    meta_text = f"{title} {description} {tags}"

    duration = 0
    try:
        duration = float(meta.get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0

    words = max(1, len(body.split()))
    scores = {}
    signals = {}
    for name, sigs in (("automation", AUTO), ("learning", LEARN), ("talk", TALK)):
        bg, sg = hits(body, sigs)
        mg, _ = hits(meta_text, sigs)
        scores[name] = bg * (1000.0 / words) + mg * META_MULT
        signals[name] = sg

    auto_w, _ = hits(body, CODING)
    meta_cw, _ = hits(meta_text, CODING)
    coding = auto_w * (1000.0 / words) + meta_cw * META_MULT
    scores["automation"] += coding * 0.8
    scores["coding"] = coding

    if 0 < duration < 60:
        scores["learning"] *= 0.6

    if duration >= 1800:
        scores["learning"] *= 2

    auto, learn, talk = scores["automation"], scores["learning"], scores["talk"]

    if auto >= 3 and auto >= learn and auto >= talk:
        category = "automation"
    elif talk >= 3 and talk > auto and talk > learn:
        category = "talk"
    elif learn >= 4 and learn > auto:
        category = "learning"
    elif auto >= 3:
        category = "automation"
    else:
        category = "unknown"

    order = sorted((auto, learn, talk), reverse=True)
    max_s, second = order[0], order[1]
    confidence = round(min(1.0, max(0.5, max_s / (max_s + second))) if second > 0 else 1.0, 2)

    top_signals = list(dict.fromkeys(signals.get(category, [])))[:6]
    duration_s = int(duration)

    result = {
        "category": category,
        "confidence": confidence,
        "template": TEMPLATES[category],
        "duration": duration_s,
        "scores": {k: round(v, 2) for k, v in scores.items()},
        "signals": top_signals,
    }

    with open(outpath, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    print(f"category={category} confidence={confidence} template={result['template']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())