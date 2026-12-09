import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from call_analyzer import (  # noqa: E402
    extract_mock, normalize, score_call, spend_points, format_summary, _parse_json,
)


def load(name):
    return (ROOT / "sample_calls" / name).read_text(encoding="utf-8")


def test_strong_call_is_qualified():
    fields = normalize(extract_mock(load("call_contoso_discovery.txt")))
    assert fields["cloud_provider"] == "Azure"
    assert fields["persona_level"] == "VP"
    assert fields["monthly_cloud_spend_usd"] == 80_000
    assert fields["buying_intent"] == "High"
    score, breakdown, label = score_call(fields)
    assert score == 100
    assert label == "Qualified"


def test_weak_call_is_not_qualified():
    fields = normalize(extract_mock(load("call_litware_intro.txt")))
    assert fields["cloud_provider"] == "Multi-cloud"
    assert fields["persona_level"] == "Individual contributor"
    assert fields["monthly_cloud_spend_usd"] is None
    score, _, label = score_call(fields)
    assert label == "Not qualified"
    assert score < 45


def test_spend_bands():
    assert spend_points(None) == 0
    assert spend_points(5_000) == 8
    assert spend_points(10_000) == 15
    assert spend_points(75_000) == 25


def test_normalize_handles_bad_llm_output():
    fields = normalize({"cloud_provider": "Oracle", "persona": "Head of Platform",
                        "monthly_cloud_spend_usd": "n/a", "buying_intent": "Very high"})
    assert fields["cloud_provider"] == "Unknown"
    assert fields["persona_level"] == "VP"
    assert fields["monthly_cloud_spend_usd"] is None
    assert fields["buying_intent"] == "Low"
    assert fields["pain_points"] == []


def test_parse_json_strips_code_fences():
    assert _parse_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_summary_contains_key_fields():
    fields = normalize(extract_mock(load("call_contoso_discovery.txt")))
    score, _, label = score_call(fields)
    text = format_summary("contoso", fields, score, label)
    assert "Qualified" in text
    assert "$80,000/month" in text


def test_openai_path_with_fake_client(monkeypatch):
    """The OpenAI extractor parses the model's JSON reply (no network call)."""
    import types
    import call_analyzer

    reply = '{"cloud_provider": "Azure", "persona": "CTO", "persona_level": "C-level", ' \
            '"monthly_cloud_spend_usd": 60000, "buying_intent": "High", ' \
            '"pain_points": ["cost"], "next_steps": ["demo"], "summary": "Good fit."}'

    class FakeCompletions:
        def create(self, **kwargs):
            assert kwargs["response_format"] == {"type": "json_object"}
            msg = types.SimpleNamespace(content=reply)
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])

    class FakeClient:
        def __init__(self):
            self.chat = types.SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeClient))
    fields = call_analyzer.analyze("transcript", "openai", "test-model")
    score, _, label = score_call(fields)
    assert fields["persona_level"] == "C-level"
    assert label == "Qualified" and score == 100
