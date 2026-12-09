# AI Call Analyzer

Turns a sales-call transcript into structured fields (cloud provider, persona, monthly cloud spend, buying intent, pain points, next steps), scores how qualified the call is, and posts a short summary to the sales team in Google Chat.

> **About this repo:** This is a public, clean-room rebuild of a tool I built and run at work, where it handles about 25 sales calls a day and saves the team 60–70 hours of note-taking a month. The production version is internal to my company, so this repo uses made-up sample calls and contains no company code or data.

## The problem

Reps spent time after every call writing notes and deciding whether the deal was worth pursuing. Managers couldn't compare calls because every rep noted different things.

## How it works

```
transcript.txt ──► LLM extraction (JSON) ──► normalize ──► rule-based score ──► Google Chat summary
                   OpenAI / Anthropic / mock
```

1. **Extract.** An LLM reads the transcript and returns a fixed JSON schema. A `mock` provider uses keyword rules, so the demo runs without an API key.
2. **Normalize.** Model output is coerced into the expected values, so a bad reply can't break scoring.
3. **Score.** Four dimensions worth 25 points each: cloud fit, persona seniority, monthly cloud spend and buying intent. 70+ is *Qualified*, 45–69 *Nurture*, below 45 *Not qualified*.
4. **Share.** The summary goes to a Google Chat space through an incoming webhook, and can also be saved as JSON.

Example (mock mode, sample call):

```
*Call analysis: call_contoso_discovery*
Qualification: *Qualified* (100/100)
Cloud: Azure | Persona: VP of Infrastructure (VP)
Monthly cloud spend: $80,000/month | Buying intent: High
Pain points: High cloud storage cost; Over-provisioned disks; Manual capacity management; Downtime risk during changes
Next steps: Schedule a technical demo; Scope a pilot; Send a proposal
```

## Run it

Needs Python 3.10+.

```bash
# No API key needed
python call_analyzer.py sample_calls/*.txt

# With an LLM
pip install -r requirements.txt
export OPENAI_API_KEY=...
python call_analyzer.py sample_calls/*.txt --provider openai --json-out results.json

export ANTHROPIC_API_KEY=...
python call_analyzer.py sample_calls/*.txt --provider anthropic --model <claude-model-name>

# Post summaries to Google Chat
export CALL_ANALYZER_WEBHOOK="https://chat.googleapis.com/v1/spaces/.../messages?key=...&token=..."
python call_analyzer.py sample_calls/*.txt --send
```

See `.env.example` for all settings.

## Tests

```bash
pip install pytest
python -m pytest -q
```

The tests cover extraction, scoring bands, handling of bad model output, and the OpenAI path with a fake client (no network).

## Tech

Python, OpenAI and Anthropic APIs, prompt design for structured JSON output, Google Chat webhooks.
