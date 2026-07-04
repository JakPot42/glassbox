from __future__ import annotations

from pydantic import BaseModel

from glassbox.extraction import ExtractionConfigError, extract_structured


class _Block:
    def __init__(self, text: str) -> None:
        self.text = text


class _Response:
    def __init__(self, text: str) -> None:
        self.content = [_Block(text)]


class FakeClient:
    """Returns each queued response in order, one per messages.create call."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls = 0

    class _Messages:
        def __init__(self, outer: "FakeClient") -> None:
            self._outer = outer

        def create(self, **kwargs):
            self._outer.calls += 1
            return _Response(self._outer._responses.pop(0))

    @property
    def messages(self):
        return self._Messages(self)


class Deal(BaseModel):
    company: str
    amount: float


def test_succeeds_on_first_valid_response():
    client = FakeClient(['{"company": "Acme", "amount": 12.5}'])
    result = extract_structured("describe the deal", Deal, client=client)
    assert result.succeeded
    assert result.value.company == "Acme"
    assert result.attempt_count == 1


def test_strips_markdown_fences():
    client = FakeClient(['```json\n{"company": "Acme", "amount": 1.0}\n```'])
    result = extract_structured("prompt", Deal, client=client)
    assert result.succeeded
    assert result.value.amount == 1.0


def test_repairs_bad_json_then_succeeds():
    client = FakeClient([
        "not json at all",
        '{"company": "Acme", "amount": 2.0}',
    ])
    result = extract_structured("prompt", Deal, client=client, max_repair_attempts=2)
    assert result.succeeded
    assert result.attempt_count == 2
    assert result.attempts[0].error is not None
    assert result.attempts[1].error is None
    assert client.calls == 2


def test_repairs_schema_validation_failure_then_succeeds():
    client = FakeClient([
        '{"company": "Acme"}',  # missing required 'amount'
        '{"company": "Acme", "amount": 3.0}',
    ])
    result = extract_structured("prompt", Deal, client=client, max_repair_attempts=2)
    assert result.succeeded
    assert "Schema validation failed" in result.attempts[0].error


def test_gives_up_after_max_repair_attempts():
    client = FakeClient(["bad", "still bad", "still bad again"])
    result = extract_structured("prompt", Deal, client=client, max_repair_attempts=2)
    assert not result.succeeded
    assert result.value is None
    assert result.attempt_count == 3  # 1 initial + 2 repairs
    assert client.calls == 3


def test_never_raises_on_repeated_failure():
    client = FakeClient(["x"] * 10)
    # Should not raise even though every attempt fails.
    result = extract_structured("prompt", Deal, client=client, max_repair_attempts=1)
    assert not result.succeeded


def test_raises_config_error_with_no_client_and_no_api_key(monkeypatch):
    monkeypatch.setattr("glassbox.extraction.ANTHROPIC_API_KEY", "")
    try:
        extract_structured("prompt", Deal)
        assert False, "expected ExtractionConfigError"
    except ExtractionConfigError:
        pass
