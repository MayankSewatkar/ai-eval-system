"""Replicates PriorityOS /api/themes/generate — strategic theme clustering."""

import json
import anthropic

SYSTEM_PROMPT = """You are a Senior Product Manager for a B2B SaaS company (AI Marketing & Sales Intelligence for retail/ecommerce).
Cluster product issues into 5–10 strategic themes. Each theme is a core problem area that, if fully solved, eliminates multiple issues.

Rules:
- name: 2–4 words (e.g. "Attribution Accuracy", "Onboarding Optimization", "API Reliability")
- description: one sentence — what core problem does this theme address?
- issue_ids: array of issue IDs that belong to this theme (every issue must belong to exactly one theme)
- rank: 1 = highest business impact
- budget: integer 0–100. Imagine spending $100 across all themes — allocate by expected ROI. All budgets must sum to exactly 100.

Always respond with valid JSON only. No markdown, no explanation outside the JSON."""


def cluster_themes(issues: list[dict]) -> dict:
    client = anthropic.Anthropic()
    issue_list = "\n".join(
        f"ID:{i['id']} | [{i.get('moscow','?').upper()}] {i['title']}"
        + (f" — {i['desc'][:120]}" if i.get("desc") else "")
        for i in issues
    )
    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1800,
        system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        messages=[{
            "role": "user",
            "content": (
                f"Cluster these {len(issues)} issues into 5–10 strategic themes:\n\n"
                f"{issue_list}\n\n"
                'Respond with:\n{"themes":[{"name":"...","description":"...","issue_ids":[1,2],"rank":1,"budget":25}]}'
            ),
        }],
    )
    text = response.content[0].text.strip().replace("```json", "").replace("```", "").strip()
    return json.loads(text)
