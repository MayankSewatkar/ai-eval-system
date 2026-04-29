"""PriorityOS AI Eval System — entry point."""

import argparse
import json
import sys
from pathlib import Path


def cmd_run(args):
    from evals.run_eval import run_eval
    output = run_eval(include_synthetic=args.synthetic)
    if args.html:
        html_path = generate_html_report(output)
        print(f"HTML report: {html_path}")


def cmd_generate(args):
    from evals.generate_synthetic import generate_all_synthetic
    print("Generating synthetic PriorityOS test cases from goldens...")
    generate_all_synthetic(variations_per_golden=args.variations)


def cmd_demo(args):
    """Run the classifier interactively on a single issue."""
    from agent.classifier import classify
    print("\nPriorityOS Classifier Demo")
    print("-" * 50)
    title = input("Issue title: ").strip() or "ROAS dashboard returns 0 for all enterprise accounts"
    desc  = input("Description (optional): ").strip()
    source = input("Source [support/cs/sales/analytics/internal]: ").strip() or "support"
    tier   = input("Tier [standard/vip]: ").strip() or "standard"

    print("\nClassifying...\n")
    result = classify(title, desc, source, tier)
    moscow = result.get("moscow", "?").upper()
    rice = result.get("rice", {})
    reach_eff = rice.get("reach", "?")
    impact = rice.get("impact", "?")
    conf = rice.get("confidence", "?")
    effort = rice.get("effort", "?")
    rice_score = (
        round((reach_eff * impact * (conf / 100)) / effort, 1)
        if all(isinstance(v, (int, float)) for v in [reach_eff, impact, conf, effort]) and effort
        else "?"
    )
    print(f"MoSCoW:  {moscow}")
    print(f"Reason:  {result.get('moscow_reasoning','')}")
    print(f"RICE:    R={reach_eff} I={impact} C={conf} E={effort}  →  score={rice_score}")
    print(f"Reason:  {result.get('rice_reasoning','')}")


def generate_html_report(output: dict) -> str:
    summary = output["summary"]
    results = output["results"]

    rows = ""
    for r in results:
        status_class = "pass" if r.get("passed") else ("critical" if r.get("critical_error") else "fail")
        status_label = "PASS" if r.get("passed") else ("CRIT" if r.get("critical_error") else "FAIL")

        # Format input summary based on type
        eval_type = r.get("type", "")
        inp = r.get("input", {})
        if eval_type == "classify":
            input_html = f'<strong>{inp.get("title","")[:80]}</strong><br><small>{inp.get("source","")} · {inp.get("tier","")}</small>'
            output_html = (
                f'<span class="badge {_moscow_class(r.get("output",{}).get("moscow",""))}">'
                f'{r.get("output",{}).get("moscow","?").upper()}</span>'
                f'<br><small>{_rice_str(r.get("output",{}))}</small>'
            )
        elif eval_type == "themes":
            themes = r.get("output", {}).get("themes", [])
            input_html = f'{len(inp.get("issues",[]))} issues'
            output_html = f'{len(themes)} themes, budget={sum(t.get("budget",0) for t in themes)}'
        else:
            input_html = inp.get("theme_name", "")
            sols = r.get("output", {}).get("solutions", [])
            output_html = f'{len(sols)} solutions'

        scores_html = "".join(
            f'<span class="score-pill">{k.replace("_"," ")}: {v}</span>'
            for k, v in r.get("scores", {}).items()
        )
        rows += f"""
        <tr class="row-{status_class}">
          <td>{r.get('golden_id','')}</td>
          <td><span class="type-badge type-{eval_type}">{eval_type}</span></td>
          <td>{r.get('category','')}</td>
          <td>{input_html}</td>
          <td>{output_html}</td>
          <td class="avg-score">{r.get('average_score','')}</td>
          <td>{scores_html}</td>
          <td><span class="badge {status_class}">{status_label}</span></td>
        </tr>"""

    dim_rows = ""
    for dim, score in summary.get("average_scores", {}).items():
        pct = int((score / 5) * 100)
        dim_rows += f"""
        <div class="dim-row">
          <span class="dim-name">{dim.replace("_", " ").title()}</span>
          <div class="bar-track"><div class="bar-fill" style="width:{pct}%"></div></div>
          <span class="dim-score">{score}/5</span>
        </div>"""

    type_rows = ""
    for t, stats in summary.get("by_type", {}).items():
        pct = round(stats["passed"] / stats["total"] * 100) if stats["total"] else 0
        type_rows += f'<div class="type-stat"><span>{t}</span><span>{stats["passed"]}/{stats["total"]} ({pct}%)</span></div>'

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>PriorityOS — AI Eval Report</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
         margin: 0; background: #0f1117; color: #e2e8f0; }}
  .header {{ background: linear-gradient(135deg, #0d1b2a, #1a0533);
             padding: 40px 60px; border-bottom: 1px solid #2d3748; }}
  h1 {{ margin: 0; font-size: 28px; color: #a78bfa; }}
  .subtitle {{ color: #718096; margin-top: 6px; }}
  .content {{ padding: 40px 60px; }}
  .stats-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 20px; margin-bottom: 40px; }}
  .stat-card {{ background: #1a202c; border: 1px solid #2d3748; border-radius: 12px; padding: 24px; }}
  .stat-value {{ font-size: 36px; font-weight: 700; color: #a78bfa; }}
  .stat-label {{ color: #718096; font-size: 13px; margin-top: 4px; }}
  .section {{ background: #1a202c; border: 1px solid #2d3748; border-radius: 12px;
              padding: 28px; margin-bottom: 32px; }}
  .section h2 {{ margin: 0 0 20px; font-size: 14px; color: #a0aec0; text-transform: uppercase;
                letter-spacing: 1px; }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }}
  .dim-row {{ display: flex; align-items: center; gap: 16px; margin-bottom: 12px; }}
  .dim-name {{ width: 220px; font-size: 13px; color: #cbd5e0; }}
  .bar-track {{ flex: 1; background: #2d3748; border-radius: 99px; height: 8px; }}
  .bar-fill {{ background: linear-gradient(90deg, #6d28d9, #a78bfa); border-radius: 99px; height: 8px; }}
  .dim-score {{ width: 50px; text-align: right; color: #a78bfa; font-weight: 600; font-size: 13px; }}
  .type-stat {{ display: flex; justify-content: space-between; padding: 8px 0;
                border-bottom: 1px solid #2d3748; font-size: 14px; color: #cbd5e0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th {{ text-align: left; padding: 10px 12px; background: #2d3748; color: #a0aec0;
        text-transform: uppercase; font-size: 10px; letter-spacing: 0.5px; }}
  td {{ padding: 12px; border-bottom: 1px solid #2d3748; vertical-align: top; }}
  .row-pass td {{ background: #0d1f0d; }}
  .row-fail td {{ background: #1f0d0d; }}
  .row-critical td {{ background: #1f1100; }}
  .avg-score {{ font-weight: 700; color: #a78bfa; text-align: center; }}
  .score-pill {{ display: inline-block; background: #2d3748; border-radius: 99px;
                 padding: 2px 7px; margin: 2px; font-size: 10px; color: #a0aec0; }}
  .badge {{ padding: 3px 10px; border-radius: 99px; font-size: 11px; font-weight: 700; text-transform: uppercase; }}
  .badge.pass {{ background: #276749; color: #9ae6b4; }}
  .badge.fail {{ background: #742a2a; color: #feb2b2; }}
  .badge.critical {{ background: #7b341e; color: #fbd38d; }}
  .badge.must {{ background: #742a2a; color: #feb2b2; }}
  .badge.should {{ background: #744210; color: #fbd38d; }}
  .badge.could {{ background: #1a365d; color: #90cdf4; }}
  .badge.wont {{ background: #1a202c; color: #718096; }}
  .type-badge {{ padding: 2px 8px; border-radius: 4px; font-size: 10px; font-weight: 600;
                 text-transform: uppercase; letter-spacing: 0.5px; }}
  .type-classify {{ background: #2d1b69; color: #c4b5fd; }}
  .type-themes {{ background: #1a365d; color: #90cdf4; }}
  .type-solutions {{ background: #276749; color: #9ae6b4; }}
  .ts {{ color: #4a5568; font-size: 12px; margin-top: 8px; }}
</style>
</head>
<body>
<div class="header">
  <h1>PriorityOS — AI Eval Report</h1>
  <div class="subtitle">Evaluating MoSCoW classifier · RICE calibration · Theme clustering · Solution strategies</div>
  <div class="ts">Run at {summary['run_at']}</div>
</div>
<div class="content">
  <div class="stats-grid">
    <div class="stat-card">
      <div class="stat-value">{summary['pass_rate']}</div>
      <div class="stat-label">Pass Rate ({summary['passed']}/{summary['total_cases']})</div>
    </div>
    <div class="stat-card">
      <div class="stat-value">{summary['overall_score']}/5</div>
      <div class="stat-label">Overall Score</div>
    </div>
    <div class="stat-card">
      <div class="stat-value" style="color:{'#fc8181' if summary['critical_errors'] > 0 else '#68d391'}">{summary['critical_errors']}</div>
      <div class="stat-label">Critical Errors</div>
    </div>
    <div class="stat-card">
      <div class="stat-value">{summary['total_cases']}</div>
      <div class="stat-label">Total Test Cases</div>
    </div>
  </div>

  <div class="two-col">
    <div class="section">
      <h2>Scores by Dimension</h2>
      {dim_rows}
    </div>
    <div class="section">
      <h2>By Eval Type</h2>
      {type_rows}
    </div>
  </div>

  <div class="section">
    <h2>Individual Results</h2>
    <table>
      <thead>
        <tr>
          <th>ID</th><th>Type</th><th>Category</th><th>Input</th>
          <th>Output</th><th>Avg</th><th>Dimension Scores</th><th>Status</th>
        </tr>
      </thead>
      <tbody>{rows}</tbody>
    </table>
  </div>
</div>
</body>
</html>"""

    from datetime import datetime
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = f"reports/eval_{ts}.html"
    with open(path, "w") as f:
        f.write(html)
    return path


def _moscow_class(moscow: str) -> str:
    return {"must": "must", "should": "should", "could": "could", "wont": "wont"}.get(moscow, "")


def _rice_str(output: dict) -> str:
    rice = output.get("rice", {})
    if not rice:
        return ""
    r, i, c, e = rice.get("reach","?"), rice.get("impact","?"), rice.get("confidence","?"), rice.get("effort","?")
    try:
        score = round((r * i * (c / 100)) / e, 1)
    except Exception:
        score = "?"
    return f"R={r} I={i} C={c} E={e} → {score}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PriorityOS AI Eval System")
    sub = parser.add_subparsers(dest="command")

    run_p = sub.add_parser("run", help="Run eval on goldens")
    run_p.add_argument("--synthetic", action="store_true", help="Include synthetic cases")
    run_p.add_argument("--html", action="store_true", help="Generate HTML report")
    run_p.set_defaults(func=cmd_run)

    gen_p = sub.add_parser("generate", help="Generate synthetic test cases")
    gen_p.add_argument("--variations", type=int, default=3, help="Variations per golden")
    gen_p.set_defaults(func=cmd_generate)

    demo_p = sub.add_parser("demo", help="Interactive classifier demo")
    demo_p.set_defaults(func=cmd_demo)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)
    args.func(args)
