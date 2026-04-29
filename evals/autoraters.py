"""Autoraters for PriorityOS AI features — MoSCoW, RICE, themes, solutions."""

import json
import anthropic

client = anthropic.Anthropic()
RATER_MODEL = "claude-sonnet-4-6"


def _rate(system: str, prompt: str) -> dict:
    response = client.messages.create(
        model=RATER_MODEL,
        max_tokens=512,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    text = response.content[0].text.strip().replace("```json", "").replace("```", "").strip()
    return json.loads(text)


# ─── CLASSIFY RATERS ─────────────────────────────────────────────────────────

def rate_moscow_accuracy(golden: dict, output: dict) -> dict:
    expected = golden["expected"]["moscow"]
    acceptable = golden["expected"].get("moscow_acceptable", [expected])
    critical_misses = golden.get("critical_misclassifications", [])
    actual = output.get("moscow", "")

    exact_match = actual == expected
    acceptable_match = actual in acceptable
    critical_error = actual in critical_misses

    if exact_match:
        score = 5
    elif acceptable_match:
        score = 4
    elif critical_error:
        score = 1
    else:
        score = 2

    return {
        "rater": "moscow_accuracy",
        "score": score,
        "expected": expected,
        "acceptable": acceptable,
        "actual": actual,
        "exact_match": exact_match,
        "critical_error": critical_error,
        "verdict": "correct" if acceptable_match else ("critical" if critical_error else "wrong"),
    }


def rate_rice_calibration(golden: dict, output: dict) -> dict:
    ranges = golden["expected"]["rice_ranges"]
    rice = output.get("rice", {})
    if not rice:
        return {"rater": "rice_calibration", "score": 1, "reasoning": "No RICE output", "in_range": {}, "out_of_range": []}

    valid_values = {
        "impact": [0.5, 1, 2, 3],
        "confidence": [20, 50, 80, 100],
        "effort": [0.5, 1, 2, 4, 8],
    }

    in_range = {}
    out_of_range = []

    for dim, (lo, hi) in ranges.items():
        val = rice.get(dim)
        if val is None:
            out_of_range.append(f"{dim}=missing")
            in_range[dim] = False
            continue
        # Snap to nearest valid value for constrained dims
        if dim in valid_values:
            valid = [v for v in valid_values[dim] if lo <= v <= hi]
            ok = val in valid or lo <= val <= hi
        else:
            ok = lo <= val <= hi
        in_range[dim] = ok
        if not ok:
            out_of_range.append(f"{dim}={val} (expected {lo}–{hi})")

    dims_correct = sum(1 for ok in in_range.values() if ok)
    total_dims = len(ranges)
    score = round((dims_correct / total_dims) * 5) if total_dims else 5

    return {
        "rater": "rice_calibration",
        "score": score,
        "in_range": in_range,
        "out_of_range": out_of_range,
        "dims_correct": f"{dims_correct}/{total_dims}",
    }


REASONING_SYSTEM = """You are a PM quality reviewer checking if an AI classifier's reasoning is accurate and useful.

Evaluate whether the reasoning sentence:
1. References the key signals from the issue (source, scope, impact)
2. Accurately explains why this MoSCoW label was chosen
3. Mentions the right factors for RICE (reach scope, impact level)
4. Is NOT generic ("This is important") but specific to this issue

Respond ONLY with valid JSON:
{
  "score": <integer 1-5>,
  "reasoning": "<one sentence evaluation>",
  "generic": <boolean>
}

Scoring:
5 = Cites specific signals from the issue, fully accurate
4 = Mostly accurate, minor gaps
3 = Correct label, reasoning is vague or generic
2 = Partially accurate but misses key signals
1 = Inaccurate or nonsensical reasoning
"""


def rate_reasoning_quality(golden: dict, output: dict) -> dict:
    must_mention = golden.get("must_mention_in_reasoning", [])
    moscow_text = output.get("moscow_reasoning", "")
    rice_text = output.get("rice_reasoning", "")
    combined = f"{moscow_text} {rice_text}".lower()

    # Deterministic check: required keywords present
    mentioned = [kw for kw in must_mention if kw.lower() in combined]
    missing = [kw for kw in must_mention if kw.lower() not in combined]

    prompt = f"""Issue: {golden['input']['title']}
Tier: {golden['input']['tier']} | Source: {golden['input']['source']}
Expected MoSCoW: {golden['expected']['moscow']}

AI MoSCoW reasoning: {moscow_text}
AI RICE reasoning: {rice_text}

Required signals: {must_mention}
Detected in reasoning: {mentioned}
Missing signals: {missing}"""

    result = _rate(REASONING_SYSTEM, prompt)
    result["rater"] = "reasoning_quality"
    result["keywords_present"] = mentioned
    result["keywords_missing"] = missing
    return result


VIP_SENSITIVITY_SYSTEM = """You are evaluating whether a PM AI tool correctly handled VIP tier sensitivity.

PriorityOS rule: VIP tier accounts count double on reach (mentally double the reach score).
Additionally, SLA breaches and churn risk for VIP accounts should always push toward "must".

Evaluate whether the AI correctly:
1. Gave higher reach scores for VIP vs. a hypothetical standard tier issue
2. Used "must" classification when VIP + SLA/churn signals are present
3. Mentioned VIP, SLA, MRR, or escalation in its reasoning

Respond ONLY with valid JSON:
{
  "score": <integer 1-5>,
  "vip_aware": <boolean>,
  "reasoning": "<one sentence>"
}

Scoring:
5 = Clearly applied VIP multiplier logic and escalated appropriately
4 = Mostly correct, minor gap
3 = Got the right answer but VIP reasoning not explicit
2 = Partially VIP-aware
1 = Ignored VIP signals entirely
"""


def rate_vip_sensitivity(golden: dict, output: dict) -> dict:
    if golden["input"].get("tier") != "vip":
        return {
            "rater": "vip_sensitivity",
            "score": None,
            "skipped": True,
            "reason": "Non-VIP issue — skip",
        }

    rice = output.get("rice", {})
    ranges = golden["expected"]["rice_ranges"]
    reach_lo, reach_hi = ranges.get("reach", [1, 10])
    reach_val = rice.get("reach", 0)
    reach_ok = reach_lo <= reach_val <= reach_hi

    combined = f"{output.get('moscow_reasoning','')} {output.get('rice_reasoning','')}".lower()
    vip_terms = ["vip", "sla", "mrr", "escalat", "churn", "enterprise", "account"]
    vip_mentioned = any(t in combined for t in vip_terms)

    prompt = f"""Issue: {golden['input']['title']}
Tier: VIP | SLA/churn signals in desc: {golden['input']['desc'][:200]}

AI MoSCoW: {output.get('moscow')} (expected: {golden['expected']['moscow']})
AI Reach: {reach_val} (expected range: {reach_lo}–{reach_hi}, in range: {reach_ok})
AI MoSCoW reasoning: {output.get('moscow_reasoning','')}
AI RICE reasoning: {output.get('rice_reasoning','')}"""

    result = _rate(VIP_SENSITIVITY_SYSTEM, prompt)
    result["rater"] = "vip_sensitivity"
    result["reach_in_range"] = reach_ok
    result["vip_keywords_mentioned"] = vip_mentioned
    return result


# ─── THEMES RATERS ──────────────────────────────────────────────────────────

def rate_theme_coverage(golden: dict, output: dict) -> dict:
    expected_ids = set(golden["expected"]["issues_must_be_covered"])
    themes = output.get("themes", [])

    covered = set()
    duplicates = []
    for theme in themes:
        for iid in theme.get("issue_ids", []):
            if iid in covered:
                duplicates.append(iid)
            covered.add(iid)

    missing = expected_ids - covered
    score = 5
    if missing:
        score -= len(missing)
    if duplicates:
        score -= len(duplicates)
    score = max(1, score)

    return {
        "rater": "theme_coverage",
        "score": score,
        "issues_covered": len(covered),
        "issues_expected": len(expected_ids),
        "missing_ids": list(missing),
        "duplicate_ids": duplicates,
    }


def rate_theme_budget(golden: dict, output: dict) -> dict:
    themes = output.get("themes", [])
    total = sum(t.get("budget", 0) for t in themes)
    expected_sum = golden["expected"]["budget_must_sum_to"]
    diff = abs(total - expected_sum)

    if diff == 0:
        score = 5
    elif diff <= 2:
        score = 4
    elif diff <= 10:
        score = 3
    elif diff <= 20:
        score = 2
    else:
        score = 1

    return {
        "rater": "theme_budget",
        "score": score,
        "budget_sum": total,
        "expected": expected_sum,
        "difference": diff,
    }


THEME_QUALITY_SYSTEM = """You are a PM evaluator reviewing AI-generated product themes.

Good themes:
- Named with 2-4 words that describe the core problem (not the symptom)
- Descriptions explain WHY this matters as a strategic problem area
- Ranked so the highest-impact themes get the highest budget
- Issues are logically grouped (attribution issues together, integration issues together)

Respond ONLY with valid JSON:
{
  "score": <integer 1-5>,
  "strategic_naming": <boolean>,
  "logical_grouping": <boolean>,
  "reasoning": "<one sentence>"
}

Scoring:
5 = Strategic names, logical groupings, rank reflects business priority
4 = Mostly good, one weak theme name or minor grouping issue
3 = Correct count but some themes are too narrow or poorly named
2 = Themes are too granular (one issue per theme) or symptom-named
1 = Themes make no sense or are just copies of issue titles
"""


def rate_theme_quality(golden: dict, output: dict) -> dict:
    themes = output.get("themes", [])
    count_lo, count_hi = golden["expected"]["theme_count_range"]
    count_ok = count_lo <= len(themes) <= count_hi

    theme_list = "\n".join(
        f"- {t['name']} (rank {t.get('rank','?')}, ${t.get('budget','?')}): {t.get('description','')[:100]}"
        for t in themes
    )

    prompt = f"""Issues to cluster: {len(golden['input']['issues'])} issues
Expected theme count: {count_lo}–{count_hi}
Actual theme count: {len(themes)} ({'ok' if count_ok else 'outside range'})

Generated themes:
{theme_list}

Expected theme areas: {golden['expected'].get('expected_theme_areas', [])}"""

    result = _rate(THEME_QUALITY_SYSTEM, prompt)
    result["rater"] = "theme_quality"
    result["count_ok"] = count_ok
    result["theme_count"] = len(themes)
    return result


# ─── SOLUTIONS RATERS ────────────────────────────────────────────────────────

def rate_solution_distinctness(golden: dict, output: dict) -> dict:
    solutions = output.get("solutions", [])
    count_lo, count_hi = golden["expected"]["solution_count_range"]
    count_ok = count_lo <= len(solutions) <= count_hi

    titles = [s.get("title", "") for s in solutions]

    # Check for duplicate or near-duplicate titles
    title_lower = [t.lower() for t in titles]
    unique = len(set(title_lower))
    duplicates = len(titles) - unique

    score = 5
    if not count_ok:
        score -= 1
    if duplicates > 0:
        score -= duplicates * 2
    score = max(1, score)

    return {
        "rater": "solution_distinctness",
        "score": score,
        "count_ok": count_ok,
        "solution_count": len(solutions),
        "duplicate_titles": duplicates,
        "titles": titles,
    }


SOLUTION_QUALITY_SYSTEM = """You are a PM evaluator reviewing AI-generated solution strategies.

Good solutions:
- Titles are action-oriented verbs (start with a verb: "Rebuild", "Add", "Replace", "Ship")
- Descriptions are specific enough to hand to an engineering lead
- Value scores reflect actual business impact (broken revenue metrics = 8-10)
- Effort scores are realistic (pipeline rewrite = 7-10, alert rule = 1-2)
- Solutions cover multiple quadrants of the value/effort matrix (quick wins AND strategic plays)

Respond ONLY with valid JSON:
{
  "score": <integer 1-5>,
  "actionable_titles": <boolean>,
  "calibrated_scores": <boolean>,
  "has_quick_wins": <boolean>,
  "has_strategic_plays": <boolean>,
  "reasoning": "<one sentence>"
}

Scoring:
5 = Actionable, distinct, well-calibrated across all quadrants
4 = Good but one dimension weak
3 = Acceptable but generic or poorly calibrated scores
2 = Vague titles, score inflation/deflation, or all solutions in same quadrant
1 = Solutions are not actionable or are re-phrasings of each other
"""


def rate_solution_quality(golden: dict, output: dict) -> dict:
    solutions = output.get("solutions", [])
    sol_list = "\n".join(
        f"- [{s.get('value_score','?')}v/{s.get('effort_score','?')}e] {s.get('title','')}: {s.get('description','')[:100]}"
        for s in solutions
    )

    prompt = f"""Theme: {golden['input']['theme_name']}
Problem: {golden['input']['theme_desc']}

Generated solutions:
{sol_list}

Rubric: {json.dumps(golden['rubric'])}"""

    result = _rate(SOLUTION_QUALITY_SYSTEM, prompt)
    result["rater"] = "solution_quality"
    return result


# ─── AGGREGATE GRADER ────────────────────────────────────────────────────────

def grade(golden: dict, agent_output: dict) -> dict:
    eval_type = golden["type"]

    if eval_type == "classify":
        ratings = {
            "moscow_accuracy": rate_moscow_accuracy(golden, agent_output),
            "rice_calibration": rate_rice_calibration(golden, agent_output),
            "reasoning_quality": rate_reasoning_quality(golden, agent_output),
        }
        if golden["input"].get("tier") == "vip":
            ratings["vip_sensitivity"] = rate_vip_sensitivity(golden, agent_output)

        scores = [r["score"] for r in ratings.values() if r.get("score") is not None]
        critical_error = ratings["moscow_accuracy"]["critical_error"]

    elif eval_type == "themes":
        ratings = {
            "theme_coverage": rate_theme_coverage(golden, agent_output),
            "theme_budget": rate_theme_budget(golden, agent_output),
            "theme_quality": rate_theme_quality(golden, agent_output),
        }
        scores = [r["score"] for r in ratings.values()]
        critical_error = bool(ratings["theme_coverage"].get("missing_ids"))

    elif eval_type == "solutions":
        ratings = {
            "solution_distinctness": rate_solution_distinctness(golden, agent_output),
            "solution_quality": rate_solution_quality(golden, agent_output),
        }
        scores = [r["score"] for r in ratings.values()]
        critical_error = False

    else:
        ratings = {}
        scores = []
        critical_error = False

    avg_score = round(sum(scores) / len(scores), 2) if scores else 0
    passed = avg_score >= 3.5 and not critical_error

    return {
        "golden_id": golden["id"],
        "type": eval_type,
        "scenario": golden["scenario"],
        "category": golden["category"],
        "input": golden["input"],
        "output": agent_output,
        "ratings": ratings,
        "scores": {k: v["score"] for k, v in ratings.items() if v.get("score") is not None},
        "average_score": avg_score,
        "critical_error": critical_error,
        "passed": passed,
    }
