"""AI Call Analyzer: turn a sales-call transcript into structured fields and a
qualification score, then optionally post a summary to Google Chat.

Extraction runs through an LLM (OpenAI or Anthropic) or, with --provider mock,
through a simple keyword-based extractor so the demo runs without an API key.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

CLOUDS = ["Azure", "AWS", "GCP", "Multi-cloud", "Unknown"]
LEVELS = ["C-level", "VP", "Director", "Manager", "Individual contributor", "Unknown"]
INTENTS = ["High", "Medium", "Low"]

SYSTEM_PROMPT = """You analyze B2B sales call transcripts.
Return ONLY a JSON object with exactly these keys:
- cloud_provider: one of "Azure", "AWS", "GCP", "Multi-cloud", "Unknown"
- persona: the prospect's job title as stated, or "Unknown"
- persona_level: one of "C-level", "VP", "Director", "Manager", "Individual contributor", "Unknown"
- monthly_cloud_spend_usd: a number if the prospect states or clearly implies monthly cloud spend, else null
- buying_intent: one of "High", "Medium", "Low"
- pain_points: list of short strings
- next_steps: list of short strings
- summary: two sentences maximum
Use only what is said in the transcript. Do not guess numbers."""

# Scoring weights. Each dimension is worth up to 25 points (100 total).
TARGET_CLOUD_POINTS = {"Azure": 25, "Multi-cloud": 20, "AWS": 15, "GCP": 15, "Unknown": 0}
LEVEL_POINTS = {"C-level": 25, "VP": 25, "Director": 20, "Manager": 12,
                "Individual contributor": 5, "Unknown": 0}
INTENT_POINTS = {"High": 25, "Medium": 15, "Low": 5}


# ----------------------------------------------------------------- extraction

def extract_mock(transcript: str) -> dict:
    """Keyword-based extractor used for offline demos and tests."""
    text = transcript.lower()

    cloud_patterns = {"Azure": r"\bazure\b", "AWS": r"\baws\b|amazon web services",
                      "GCP": r"\bgcp\b|google cloud"}
    found = [c for c, pat in cloud_patterns.items() if re.search(pat, text)]
    cloud = "Multi-cloud" if len(found) > 1 else (found[0] if found else "Unknown")

    persona = "Unknown"
    m = re.search(r"\bi(?:'m| am) (?:the |a |an )?([a-z][a-z &/-]{2,60}?)(?: at | for | on |[.,\n])", text)
    if m:
        persona = _title_case(m.group(1).strip())
    level = _level_from_title(persona)

    spend = None
    m = re.search(r"\$\s?([\d,.]+)\s*(k|thousand)?\s*(?:a|per|/)\s*month", text)
    if m:
        spend = float(m.group(1).replace(",", ""))
        if m.group(2):
            spend *= 1000

    high = ["budget approved", "this quarter", "start a pilot", "ready to move", "send the contract"]
    medium = ["next quarter", "evaluate", "follow-up", "follow up", "share a proposal", "demo"]
    if any(k in text for k in high):
        intent = "High"
    elif any(k in text for k in medium):
        intent = "Medium"
    else:
        intent = "Low"

    pains = [p for p, kw in (
        ("High cloud storage cost", "cost"),
        ("Over-provisioned disks", "over-provision"),
        ("Manual capacity management", "manual"),
        ("Downtime risk during changes", "downtime"),
    ) if kw in text]

    steps = []
    if "demo" in text:
        steps.append("Schedule a technical demo")
    if "pilot" in text:
        steps.append("Scope a pilot")
    if "proposal" in text:
        steps.append("Send a proposal")

    return {
        "cloud_provider": cloud,
        "persona": persona,
        "persona_level": level,
        "monthly_cloud_spend_usd": spend,
        "buying_intent": intent,
        "pain_points": pains,
        "next_steps": steps,
        "summary": "Keyword-based summary (mock mode). Run with an LLM provider for a written summary.",
    }


def _title_case(title: str) -> str:
    small = {"of", "and", "the", "for", "on"}
    upper = {"vp", "cto", "cio", "ceo", "cfo", "it", "svp", "evp"}
    words = []
    for i, w in enumerate(title.split()):
        if w in upper:
            words.append(w.upper())
        elif w in small and i > 0:
            words.append(w)
        else:
            words.append(w.capitalize())
    return " ".join(words)


def _level_from_title(title: str) -> str:
    t = title.lower()
    if any(k in t for k in ("chief", "cto", "cio", "ceo", "cfo", "founder")):
        return "C-level"
    if "vp" in t or "vice president" in t or t.startswith("head of"):
        return "VP"
    if "director" in t:
        return "Director"
    if "manager" in t or "lead" in t:
        return "Manager"
    if t == "unknown":
        return "Unknown"
    return "Individual contributor"


def _parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    return json.loads(text)


def extract_openai(transcript: str, model: str) -> dict:
    from openai import OpenAI  # imported here so mock mode needs no packages

    client = OpenAI()
    resp = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": transcript},
        ],
    )
    return _parse_json(resp.choices[0].message.content)


def extract_anthropic(transcript: str, model: str) -> dict:
    import anthropic

    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=model,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": transcript}],
    )
    return _parse_json(resp.content[0].text)


def normalize(fields: dict) -> dict:
    """Coerce LLM output into the expected schema so scoring never crashes."""
    out = dict(fields)
    out["cloud_provider"] = out.get("cloud_provider") if out.get("cloud_provider") in CLOUDS else "Unknown"
    out["persona"] = out.get("persona") or "Unknown"
    if out.get("persona_level") not in LEVELS:
        out["persona_level"] = _level_from_title(out["persona"])
    spend = out.get("monthly_cloud_spend_usd")
    try:
        out["monthly_cloud_spend_usd"] = float(spend) if spend not in (None, "") else None
    except (TypeError, ValueError):
        out["monthly_cloud_spend_usd"] = None
    out["buying_intent"] = out.get("buying_intent") if out.get("buying_intent") in INTENTS else "Low"
    out["pain_points"] = list(out.get("pain_points") or [])
    out["next_steps"] = list(out.get("next_steps") or [])
    out["summary"] = out.get("summary") or ""
    return out


# -------------------------------------------------------------------- scoring

def spend_points(spend: float | None) -> int:
    if spend is None:
        return 0
    if spend >= 50_000:
        return 25
    if spend >= 10_000:
        return 15
    return 8 if spend > 0 else 0


def score_call(fields: dict) -> tuple[int, dict, str]:
    """Return (score 0-100, breakdown, qualification label)."""
    breakdown = {
        "cloud": TARGET_CLOUD_POINTS.get(fields["cloud_provider"], 0),
        "persona": LEVEL_POINTS.get(fields["persona_level"], 0),
        "spend": spend_points(fields["monthly_cloud_spend_usd"]),
        "intent": INTENT_POINTS.get(fields["buying_intent"], 0),
    }
    score = sum(breakdown.values())
    if score >= 70:
        label = "Qualified"
    elif score >= 45:
        label = "Nurture"
    else:
        label = "Not qualified"
    return score, breakdown, label


# -------------------------------------------------------------------- output

def format_summary(call_name: str, fields: dict, score: int, label: str) -> str:
    spend = fields["monthly_cloud_spend_usd"]
    spend_txt = f"${spend:,.0f}/month" if spend is not None else "not stated"
    lines = [
        f"*Call analysis: {call_name}*",
        f"Qualification: *{label}* ({score}/100)",
        f"Cloud: {fields['cloud_provider']} | Persona: {fields['persona']} ({fields['persona_level']})",
        f"Monthly cloud spend: {spend_txt} | Buying intent: {fields['buying_intent']}",
    ]
    if fields["pain_points"]:
        lines.append("Pain points: " + "; ".join(fields["pain_points"]))
    if fields["next_steps"]:
        lines.append("Next steps: " + "; ".join(fields["next_steps"]))
    if fields["summary"]:
        lines.append(fields["summary"])
    return "\n".join(lines)


def post_to_google_chat(webhook_url: str, text: str) -> None:
    req = urllib.request.Request(
        webhook_url,
        data=json.dumps({"text": text}).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=UTF-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def analyze(transcript: str, provider: str, model: str | None) -> dict:
    if provider == "openai":
        raw = extract_openai(transcript, model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini"))
    elif provider == "anthropic":
        model = model or os.environ.get("ANTHROPIC_MODEL")
        if not model:
            raise SystemExit("Set --model or ANTHROPIC_MODEL for the anthropic provider.")
        raw = extract_anthropic(transcript, model)
    else:
        raw = extract_mock(transcript)
    return normalize(raw)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze sales call transcripts.")
    parser.add_argument("transcripts", nargs="+", help="Transcript .txt files")
    parser.add_argument("--provider", choices=["mock", "openai", "anthropic"], default="mock")
    parser.add_argument("--model", help="Model name for the chosen provider")
    parser.add_argument("--webhook", default=os.environ.get("CALL_ANALYZER_WEBHOOK"),
                        help="Google Chat webhook (or set CALL_ANALYZER_WEBHOOK)")
    parser.add_argument("--send", action="store_true", help="Post summaries to Google Chat")
    parser.add_argument("--json-out", help="Write all results to this JSON file")
    args = parser.parse_args(argv)

    results = []
    for path in args.transcripts:
        transcript = Path(path).read_text(encoding="utf-8")
        fields = analyze(transcript, args.provider, args.model)
        score, breakdown, label = score_call(fields)
        name = Path(path).stem
        summary = format_summary(name, fields, score, label)
        print(summary + "\n")
        if args.send and args.webhook:
            post_to_google_chat(args.webhook, summary)
        results.append({"call": name, "fields": fields, "score": score,
                        "breakdown": breakdown, "qualification": label})

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(f"Saved {len(results)} results to {args.json_out}")
    if args.send and not args.webhook:
        print("No webhook configured, so nothing was sent.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
