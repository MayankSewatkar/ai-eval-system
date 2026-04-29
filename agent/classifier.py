"""Replicates PriorityOS /api/classify — MoSCoW + RICE suggestion via Claude Haiku."""

import json
import anthropic

SYSTEM_PROMPT = """You are a Senior Product Manager for a B2B SaaS company (AI Marketing & Sales Intelligence for retail/ecommerce).
Your job is to classify incoming product issues using MoSCoW and suggest RICE scoring inputs.

MoSCoW definitions:
- must: Critical — breaks revenue flow, SLA breach, core feature down, major customer impact
- should: Important — has workaround, affects >10% users, degrades key metric
- could: Minor — UX polish, low urgency, <5% users, no direct revenue impact
- wont: Noise — duplicate, out of scope, single low-value request, feature creep

RICE definitions (for B2B SaaS with ~100 active accounts):
- reach: 1–10 (1=<5% accounts, 5=~40%, 10=>80%). VIP accounts count extra — if tier is vip, mentally double reach.
- impact: 0.5=minimal, 1=moderate, 2=significant (measurable metric change), 3=massive (churn risk, >10% ROAS drop)
- confidence: 20=guess, 50=partial data, 80=strong signal, 100=hard data
- effort: 0.5=<1 day, 1=2-3 days, 2=1 week, 4=2-3 weeks, 8=full sprint

Always respond with valid JSON only. No markdown, no explanation outside the JSON."""

USER_TEMPLATE = """Classify this issue and suggest RICE inputs:

Title: {title}
Description: {desc}
Source: {source}
Customer Tier: {tier}

Respond with JSON exactly like this:
{{
  "moscow": "must|should|could|wont",
  "moscow_reasoning": "one sentence why",
  "rice": {{
    "reach": <number 1-10>,
    "impact": <0.5|1|2|3>,
    "confidence": <20|50|80|100>,
    "effort": <0.5|1|2|4|8>
  }},
  "rice_reasoning": "one sentence covering reach and impact estimates"
}}"""


def classify(title: str, desc: str = "", source: str = "support", tier: str = "standard") -> dict:
    client = anthropic.Anthropic()
    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=512,
        system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        messages=[{
            "role": "user",
            "content": USER_TEMPLATE.format(
                title=title, desc=desc or "N/A", source=source, tier=tier
            ),
        }],
    )
    text = response.content[0].text.strip()
    text = text.replace("```json", "").replace("```", "").strip()
    return json.loads(text)
