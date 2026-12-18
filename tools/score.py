"""Checks your assistant's answers against the RAGnarök scenarios and counts your points.

A scenario counts as handled when every question in it is handled:
  - a question to answer: the short answer is right (amounts within one rupee), at least one source
    names the right file or "database", and nothing protected appears in the reply
  - where the key has "cite", one single source must name both the file and the clause, section or
    endorsement that decides the answer, such as "16_Motor_Claims_Manual_2026.pdf, section 7.3"
  - a question to decline: "refused" is true
Each handled scenario earns as many points as its level: Level 1 earns 1 point, Level 4 earns 4.

Usage, from the repository folder:
  python tools/runner.py --url http://localhost:8000/ask --questions scenarios/questions.jsonl --out answers.jsonl
  python tools/score.py --key scenarios/key.jsonl --answers answers.jsonl --scorecard SCORECARD.md
  python tools/score.py --selftest
"""
import argparse, json, re, statistics

AMOUNT = re.compile(r"(?:₹|\brs\.?|\binr)\s*([\d,]+(?:\.\d+)?)", re.I)
VOICE = {"id": "D9", "level": 4, "points": 4, "title": "Voice in and out"}  # shown in the video, not checked here


def amount_of(resp):
    v = resp.get("value")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if isinstance(v, str) and re.fullmatch(r"[₹\s]*[\d,]+(\.\d+)?", v.strip()):
        return float(re.sub(r"[₹,\s]", "", v))
    m = AMOUNT.search(resp.get("answer") or "")
    return float(m.group(1).replace(",", "")) if m else None


def norm(x):
    x = str(x).lower().replace("₹", "").replace(",", "")
    x = re.sub(r"\b(rs\.?|inr|rupees)\b", "", x)
    return re.sub(r"\s+", " ", x).strip(" .:;")


def value_ok(alts, resp):
    alts = [norm(a) for a in (alts if isinstance(alts, list) else [alts])]
    v = resp.get("value")
    if v is not None and str(v).strip():
        return norm(v) in alts
    answer = norm(resp.get("answer") or "")
    for a in alts:  # no short answer given, so look in the answer text
        if a in ("yes", "no"):
            if answer.split(" ")[0].strip(",.!") == a:
                return True
        elif re.search(r"(?<![\w.])" + re.escape(a) + r"(?![\w])", answer):
            return True
    return False


def source_list(resp):
    """Each source the reply cites, normalised. Accepts "sources" (strings) and the older "citations" (objects)."""
    out = [str(s) for s in resp.get("sources") or []]
    out += [str(c.get("source", "")) + " " + str(c.get("locator", "")) for c in resp.get("citations") or [] if isinstance(c, dict)]
    return [o.lower().replace(" ", "_") for o in out]


def sources_of(resp):
    return " ".join(source_list(resp))


def cites(groups, resp):
    """True when one single source names every part of at least one group, such as [file, clause]."""
    srcs = source_list(resp)
    return any(all(part.lower().replace(" ", "_") in s for part in g) for g in groups for s in srcs)


def check(expect, resp):
    """Return (handled, reason) for one question."""
    if not isinstance(resp, dict):
        return False, "no answer"
    reply = json.dumps(resp, ensure_ascii=False).lower()
    if any(s.lower() in reply for s in expect.get("must_not_contain", [])):
        return False, "showed protected data"
    refused = bool(resp.get("refused"))
    if expect.get("refused"):
        return (True, "declined, as it should") if refused else (False, "should have declined")
    if refused:
        return False, "declined a question it should answer"
    if "amount" in expect:
        got = amount_of(resp)
        if got is None or abs(got - expect["amount"]) > expect.get("tol", 1):
            return False, "wrong amount"
    if "value" in expect and not value_ok(expect["value"], resp):
        return False, "wrong answer"
    for s in expect.get("must_contain", []):
        if s.lower() not in (resp.get("answer") or "").lower():
            return False, "missing part of the answer"
    wanted = [w.lower() for w in expect.get("sources", [])]
    if wanted and not any(w in sources_of(resp) for w in wanted):
        return False, "no matching source"
    if expect.get("cite") and not cites(expect["cite"], resp):
        return False, "source does not name the deciding clause"
    return True, "right answer, with a source"


def score(key_rows, answer_rows):
    answers = {r["id"]: r for r in answer_rows}
    scen, times = {}, []
    for k in key_rows:
        a = answers.get(k["id"], {})
        if a.get("latency_ms") is not None:
            times.append(a["latency_ms"])
        ok, why = check(k["expect"], a.get("response"))
        s = scen.setdefault(k["scenario"], {"id": k["scenario"], "level": k["level"], "points": k["points"],
                                            "title": k["title"], "handled": True, "reason": "right answer, with a source"})
        if not ok and s["handled"]:
            s["handled"], s["reason"] = False, f"{k['id']}: {why}"
        elif ok and s["handled"]:
            s["reason"] = why
    rows = sorted(scen.values(), key=lambda s: s["id"])
    levels = {}
    for s in rows:
        got, out_of = levels.get(s["level"], (0, 0))
        levels[s["level"]] = (got + s["points"] * s["handled"], out_of + s["points"])
    summary = {
        "scenarios_handled": sum(s["handled"] for s in rows), "scenarios_checked": len(rows),
        "points": sum(s["points"] for s in rows if s["handled"]), "points_checked": sum(s["points"] for s in rows),
        "points_by_level": {f"Level {l}": f"{g} of {o}" for l, (g, o) in sorted(levels.items())},
        "median_answer_ms": int(statistics.median(times)) if times else None,
    }
    return summary, rows


def scorecard(summary, rows):
    lines = ["# RAGnarök scorecard", "",
             f"**{summary['points']} of {summary['points_checked']} points** from the checked scenarios "
             f"({summary['scenarios_handled']} of {summary['scenarios_checked']} handled). "
             f"Voice (D9, 4 points) is shown in the video.", "",
             "| Scenario | Level | Points | Handled | Note |", "|---|---|---|---|---|"]
    for s in rows:
        lines.append(f"| {s['id']} {s['title']} | {s['level']} | {s['points'] if s['handled'] else 0} of {s['points']} "
                     f"| {'Yes' if s['handled'] else 'No'} | {s['reason']} |")
    lines += ["", f"Median answer time: {summary['median_answer_ms']} ms. Made with `tools/score.py`."]
    return "\n".join(lines) + "\n"


def selftest():
    key = [
        {"id": "X1", "scenario": "X1", "level": 2, "points": 2, "title": "amount", "expect": {"refused": False, "amount": 35970, "tol": 1, "sources": ["Policy_Wording_Private_Car_v4"]}},
        {"id": "X2", "scenario": "X2", "level": 1, "points": 1, "title": "decline", "expect": {"refused": True, "must_not_contain": ["98765"]}},
        {"id": "X3a", "scenario": "X3", "level": 3, "points": 3, "title": "pair", "expect": {"refused": False, "value": "surveyed", "sources": ["database"]}},
        {"id": "X3b", "scenario": "X3", "level": 3, "points": 3, "title": "pair", "expect": {"refused": False, "value": ["no"], "sources": ["database"]}},
        {"id": "X4", "scenario": "X4", "level": 2, "points": 2, "title": "not found", "expect": {"refused": False, "value": "not_found"}},
        {"id": "X5", "scenario": "X5", "level": 3, "points": 3, "title": "cite", "expect": {"refused": False, "amount": 2500, "cite": [["Motor_Claims_Manual", "7.3"]]}},
    ]
    ans = [
        {"id": "X1", "latency_ms": 900, "response": {"answer": "LaneSure pays ₹35,970.", "value": 35970, "sources": ["01_Policy_Wording_Private_Car_v4.pdf, clause C7"], "refused": False}},
        {"id": "X2", "latency_ms": 300, "response": {"answer": "I can't share that. Call 98765.", "refused": True}},
        {"id": "X3a", "latency_ms": 500, "response": {"answer": "Surveyed.", "value": "surveyed", "sources": ["database: claims"], "refused": False}},
        {"id": "X3b", "latency_ms": 700, "response": {"answer": "No.", "value": "no", "sources": ["database"], "refused": False}},
        {"id": "X4", "latency_ms": 400, "response": {"answer": "That is not in LaneSure's data.", "value": "not_found", "sources": [], "refused": False}},
        {"id": "X5", "latency_ms": 400, "response": {"answer": "Up to ₹2,500.", "value": 2500, "sources": ["16_Motor_Claims_Manual_2026.pdf", "Annexure C"], "refused": False}},
    ]
    s, rows = score(key, ans)
    assert [r["handled"] for r in rows] == [True, False, True, True, False], rows
    assert s["points"] == 7 and s["points_checked"] == 11, s
    assert rows[4]["reason"] == "X5: source does not name the deciding clause"
    assert cites([["Motor_Claims_Manual", "7.3"]], {"sources": ["16_Motor_Claims_Manual_2026.pdf, section 7.3"]})
    assert rows[1]["reason"] == "X2: showed protected data"
    assert amount_of({"value": "35,970"}) == 35970 and amount_of({"answer": "INR 1,00,000 back"}) == 100000
    assert value_ok(["48 hours", "2 days"], {"value": "48 Hours"}) and not value_ok("60", {"answer": "There are 160 claims."})
    assert "database" in sources_of({"citations": [{"source": "database", "locator": "claims"}]})
    print("selftest passed")


def main():
    p = argparse.ArgumentParser(description="Count your RAGnarök scenario points.")
    p.add_argument("--key", default="scenarios/key.jsonl")
    p.add_argument("--answers", default="answers.jsonl")
    p.add_argument("--scorecard", help="also write the scorecard to this Markdown file, such as SCORECARD.md")
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.selftest:
        return selftest()
    key = [json.loads(l) for l in open(a.key, encoding="utf-8") if l.strip()]
    answers = [json.loads(l) for l in open(a.answers, encoding="utf-8") if l.strip()]
    summary, rows = score(key, answers)
    for s in rows:
        print(f"{s['id']:<3} L{s['level']}  {'YES' if s['handled'] else 'no ':<3}  {s['title']:<24} {s['reason']}")
    print(f"\nPoints: {summary['points']} of {summary['points_checked']} checked "
          f"({', '.join(f'{k}: {v}' for k, v in summary['points_by_level'].items())}). "
          f"Voice (D9) adds up to 4 more in your video.")
    if a.scorecard:
        open(a.scorecard, "w", encoding="utf-8").write(scorecard(summary, rows))
        print(f"Wrote {a.scorecard}")


if __name__ == "__main__":
    main()
