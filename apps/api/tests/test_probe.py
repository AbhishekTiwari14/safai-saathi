import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from google.genai import errors

from scripts import probe


def test_offline_probe_runs_without_provider(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["probe", "--offline"])
    monkeypatch.setattr(probe.genai, "Client", Mock(side_effect=AssertionError))
    assert probe.main() == 0
    results = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [row["case"] for row in results] == ["S01", "F01", "R01"]
    assert all(row["schema_valid"] and row["sample_checks_passed"] for row in results)
    assert results[1]["missed_pending_work"] is False


@pytest.mark.parametrize(
    ("settings", "error"),
    [
        ({}, "missing_gemini_api_key"),
        ({"GEMINI_API_KEY": "test-key"}, "free_project_unconfirmed"),
    ],
)
def test_live_requires_key_and_free_confirmation(
    tmp_path, monkeypatch, capsys, settings, error
):
    monkeypatch.setattr("sys.argv", ["probe", "--live"])
    monkeypatch.setattr(probe, "API_ROOT", tmp_path)
    monkeypatch.setattr(probe, "load_cases", list)
    (tmp_path / ".env").write_text(
        "".join(f"{name}={value}\n" for name, value in settings.items()),
        encoding="utf-8",
    )
    monkeypatch.setenv("GEMINI_API_KEY", "unused-environment-key")
    client = Mock(side_effect=AssertionError)
    monkeypatch.setattr(probe.genai, "Client", client)
    assert probe.main() == 2
    assert json.loads(capsys.readouterr().out) == {
        "status": "unmeasured",
        "error": error,
    }
    client.assert_not_called()


def test_live_probe_caps_calls_and_sends_inputs_only(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["probe", "--live"])
    monkeypatch.setattr(
        probe,
        "dotenv_values",
        lambda *args, **kwargs: {
            "GEMINI_API_KEY": "test-key",
            "GEMINI_FREE_PROJECT_CONFIRMED": "true",
        },
    )
    cases = probe.load_cases()
    client = Mock()
    client.models.generate_content.side_effect = [
        SimpleNamespace(
            text=json.dumps(probe.OFFLINE_REPLAYS[case["task"]]),
            usage_metadata=probe.types.GenerateContentResponseUsageMetadata(
                total_token_count=17
            ),
        )
        for _ in probe.MODELS
        for case in cases
    ]
    context = Mock(
        __enter__=Mock(return_value=client), __exit__=Mock(return_value=False)
    )
    factory = Mock(return_value=context)
    monkeypatch.setattr(probe.genai, "Client", factory)
    assert probe.main() == 0
    calls = client.models.generate_content.call_args_list
    assert len(calls) == 6
    assert factory.call_args.kwargs["http_options"].retry_options.attempts == 1
    for call, model, case in zip(
        calls, [model for model in probe.MODELS for _ in cases], cases * 2, strict=True
    ):
        assert call.kwargs["model"] == model
        assert json.loads(call.kwargs["contents"]) == case["input"]
    results = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert all(row["usage"] == {"total_token_count": 17} for row in results)


def test_partial_work_omission_is_reported():
    case = probe.load_cases()[1]
    client = Mock()
    client.models.generate_content.return_value = SimpleNamespace(
        text='{"completion":"complete","pendingWork":null,"plannedWork":null}',
        usage_metadata=None,
    )
    result = probe.run_case(case, probe.MODELS[0], client)
    assert result["schema_valid"] is True
    assert result["missed_pending_work"] is True
    assert result["sample_checks_passed"] is False


def test_invalid_schema_and_provider_error_are_sanitized():
    case = probe.load_cases()[0]
    client = Mock()
    client.models.generate_content.return_value = SimpleNamespace(
        text='{"durationDays":"raw-provider-text"}',
        usage_metadata=None,
    )
    result = probe.run_case(case, probe.MODELS[0], client)
    assert result["schema_valid"] is False
    assert result["error"] == "invalid_structured_output"
    client.models.generate_content.side_effect = errors.ClientError(
        429, {"message": "private"}
    )
    result = probe.run_case(case, probe.MODELS[0], client)
    assert result["schema_valid"] is None
    assert result["error"] == "provider_http_429"
