"""Replicates PriorityOS /api/solutions/generate — 4-quadrant solution strategies."""

import json
import anthropic

SYSTEM_PROMPT = """You are a Senior Product Manager for a B2B SaaS company (AI Marketing & Sales Intelligence for retail/ecommerce).
Given a strategic theme and its issues, generate 5–8 distinct solution approaches.

For each solution:
- title: 4–8 words, action-oriented (e.g. "Rebuild attribution pipeline with event replay")
- description: 1–2 sentences — what specifically would be built or changed?
- value_score: 1–10 (10 = massive revenue/retention impact; 1 = negligible)
- effort_score: 1–10 (10 = many months of eng; 1 = hours)

Solutions should represent meaningfully different approaches — not variations of the same idea.
Always respond with valid JSON only. No markdown, no explanation outside the JSON."""


def generate_solutions(theme_name: str, theme_desc: str, issues: list[dict]) -> dict:
    client = anthropic.Anthropic()
    issue_list = "\n".join(
        f"- {i['title']}" + (f": {i['desc'][:120]}" if i.get("desc") else "")
        for i in issues
    ) or "(no linked issues)"
    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1400,
        system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        messages=[{
            "role": "user",
            "content": (
                f'Theme: "{theme_name}"\nCore problem: {theme_desc}\n\n'
                f"Related issues:\n{issue_list}\n\n"
                'Respond with:\n{"solutions":[{"title":"...","description":"...","value_score":8,"effort_score":3}]}'
            ),
        }],
    )
    text = response.content[0].text.strip().replace("```json", "").replace("```", "").strip()
    return json.loads(text)
