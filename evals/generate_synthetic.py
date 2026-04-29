"""Generate synthetic classify test cases by expanding goldens with variations."""

import json
import anthropic

SYSTEM_PROMPT = """You are a test data generator for PriorityOS, a B2B SaaS PM triage tool.

Given a golden test case (a product issue with known MoSCoW classification), generate realistic
variations that test the same core behavior with different:
- Symptom description wording (technical vs. plain language)
- Severity framing (reported numbers, escalation signals)
- Source (support, sales, analytics, cs, internal)
- Customer tier (vip, standard)
- Ambiguity level (clear-cut vs. borderline)

Return ONLY a valid JSON array. Each object must have exactly these fields:
- id: string (e.g. "SYN-G001-1")
- type: "classify"
- scenario: string (one sentence)
- category: string (same category as parent)
- input: { title, desc, source, tier }
- expected: { moscow, moscow_acceptable }
- parent_golden: string (parent id)
"""


def generate_synthetic(golden: dict, num_variations: int = 3) -> list[dict]:
    if golden.get("type") != "classify":
        return []

    client = anthropic.Anthropic()
    prompt = f"""Generate {num_variations} synthetic variations of this PriorityOS classification golden:

{json.dumps(golden, indent=2)}

Each variation must be a realistic product issue for a B2B SaaS AI Marketing platform.
Return a JSON array with {num_variations} objects."""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2048,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )
    text = response.content[0].text.strip().replace("```json", "").replace("```", "").strip()
    return json.loads(text)


def generate_all_synthetic(
    goldens_path: str = "evals/goldens.json",
    output_path: str = "evals/synthetic_data.json",
    variations_per_golden: int = 3,
) -> list[dict]:
    with open(goldens_path) as f:
        goldens = json.load(f)

    # Only generate synthetic for classify goldens
    classify_goldens = [g for g in goldens if g.get("type") == "classify"]
    all_synthetic = []

    for golden in classify_goldens:
        print(f"  Generating variations for {golden['id']}: {golden['scenario']}")
        try:
            variations = generate_synthetic(golden, variations_per_golden)
            all_synthetic.extend(variations)
            print(f"    Generated {len(variations)} variations")
        except Exception as e:
            print(f"    Failed: {e}")

    with open(output_path, "w") as f:
        json.dump(all_synthetic, f, indent=2)

    print(f"\nTotal synthetic cases: {len(all_synthetic)} → {output_path}")
    return all_synthetic


if __name__ == "__main__":
    generate_all_synthetic()
