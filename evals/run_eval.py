"""Main eval pipeline — runs PriorityOS AI features on goldens and grades results."""

import json
from datetime import datetime
from pathlib import Path

from agent.classifier import classify
from agent.themes import cluster_themes
from agent.solutions import generate_solutions
from evals.autoraters import grade


def _run_agent(golden: dict) -> dict:
    eval_type = golden["type"]
    inp = golden["input"]
    if eval_type == "classify":
        return classify(inp["title"], inp.get("desc", ""), inp.get("source", "support"), inp.get("tier", "standard"))
    elif eval_type == "themes":
        return cluster_themes(inp["issues"])
    elif eval_type == "solutions":
        return generate_solutions(inp["theme_name"], inp["theme_desc"], inp["issues"])
    else:
        raise ValueError(f"Unknown golden type: {eval_type}")


def run_eval(
    goldens_path: str = "evals/goldens.json",
    output_dir: str = "reports",
    include_synthetic: bool = False,
) -> dict:
    Path(output_dir).mkdir(exist_ok=True)

    with open(goldens_path) as f:
        goldens = json.load(f)

    if include_synthetic:
        synthetic_path = "evals/synthetic_data.json"
        if Path(synthetic_path).exists():
            with open(synthetic_path) as f:
                synthetic = json.load(f)
            goldens = goldens + synthetic
            print(f"Including {len(synthetic)} synthetic cases")

    results = []
    total = len(goldens)

    print(f"\nRunning PriorityOS eval on {total} test cases...\n")
    print(f"{'ID':<10} {'Type':<12} {'Category':<28} {'Avg':<6} Status")
    print("-" * 70)

    for i, golden in enumerate(goldens):
        print(f"[{i+1}/{total}] {golden['id']} — {golden['scenario'][:55]}")
        try:
            agent_output = _run_agent(golden)
            result = grade(golden, agent_output)
            results.append(result)
            status = "PASS" if result["passed"] else ("CRIT" if result["critical_error"] else "FAIL")
            print(
                f"  {golden['id']:<10} {golden['type']:<12} {golden['category']:<28} "
                f"{result['average_score']:<6} [{status}]"
            )
        except Exception as e:
            print(f"  ERROR: {e}")
            results.append({
                "golden_id": golden["id"],
                "type": golden["type"],
                "scenario": golden["scenario"],
                "category": golden["category"],
                "error": str(e),
                "passed": False,
                "critical_error": False,
                "average_score": 0,
                "scores": {},
                "ratings": {},
            })

    passed = sum(1 for r in results if r.get("passed"))
    critical_errors = sum(1 for r in results if r.get("critical_error"))

    # Collect all dimension scores across results
    all_scores: dict[str, list] = {}
    for r in results:
        for dim, score in r.get("scores", {}).items():
            all_scores.setdefault(dim, []).append(score)

    avg_scores = {
        dim: round(sum(vals) / len(vals), 2)
        for dim, vals in all_scores.items()
    }

    by_category: dict[str, list] = {}
    for r in results:
        by_category.setdefault(r["category"], []).append(r)

    category_stats = {
        cat: {
            "total": len(items),
            "passed": sum(1 for r in items if r.get("passed")),
            "avg_score": round(sum(r.get("average_score", 0) for r in items) / len(items), 2),
        }
        for cat, items in by_category.items()
    }

    by_type: dict[str, list] = {}
    for r in results:
        by_type.setdefault(r["type"], []).append(r)

    type_stats = {
        t: {
            "total": len(items),
            "passed": sum(1 for r in items if r.get("passed")),
            "avg_score": round(sum(r.get("average_score", 0) for r in items) / len(items), 2),
        }
        for t, items in by_type.items()
    }

    summary = {
        "run_at": datetime.now().isoformat(),
        "total_cases": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": f"{round(passed/total*100, 1)}%",
        "critical_errors": critical_errors,
        "average_scores": avg_scores,
        "overall_score": round(sum(avg_scores.values()) / len(avg_scores), 2) if avg_scores else 0,
        "by_category": category_stats,
        "by_type": type_stats,
    }

    output = {"summary": summary, "results": results}

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = f"{output_dir}/eval_{ts}.json"
    with open(json_path, "w") as f:
        json.dump(output, f, indent=2)

    # Print summary
    print("\n" + "=" * 70)
    print("PRIORITYOS EVAL SUMMARY")
    print("=" * 70)
    print(f"Pass rate:       {summary['pass_rate']} ({passed}/{total})")
    print(f"Critical errors: {critical_errors}  (wrong approve/deny or missing coverage)")
    print(f"Overall score:   {summary['overall_score']}/5.0")
    print()

    if avg_scores:
        print("Scores by dimension:")
        for dim, score in avg_scores.items():
            bar = "█" * int(score) + "░" * (5 - int(score))
            print(f"  {dim:<28} {bar} {score}/5")

    print()
    print("By eval type:")
    for t, stats in type_stats.items():
        print(f"  {t:<16} {stats['passed']}/{stats['total']} passed  (avg {stats['avg_score']})")

    print()
    print("By category:")
    for cat, stats in category_stats.items():
        print(f"  {cat:<30} {stats['passed']}/{stats['total']} passed  (avg {stats['avg_score']})")

    print(f"\nResults saved to: {json_path}")
    return output
