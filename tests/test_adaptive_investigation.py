"""Regression checks for scope authority, frozen execution and bounded inference."""
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from src.axiom.adaptive_investigation import (
    _select_model, action_menu, conclusion_menu, freeze_inquiry, investigate,
)
from src.axiom.investigation_runtime import (
    LocalInvestigator, inference_account, reserve_attempt,
)
from src.axiom.semantic_projection import project
from src.discovery.fixtures import ROOT, STORE as CPI_STORE


def test_reservations_append_failures_and_enforce_slots(tmp_path):
    path = tmp_path / "budget.db"
    with patch("src.axiom.investigation_runtime.Ollama.propose", side_effect=OSError("offline")) as call:
        with pytest.raises(OSError):
            LocalInvestigator(path, "investigation", "case1:initial").propose("question", None)
        with pytest.raises(ValueError, match="slot was already reserved"):
            LocalInvestigator(path, "investigation", "case1:initial").propose("question", None)
    assert call.call_count == 1
    for index in range(5):
        reserve_attempt(path, "investigation", f"fixture:{index}", "f" * 64)
    with pytest.raises(ValueError, match="allocation exhausted"):
        reserve_attempt(path, "investigation", "seventh", "f" * 64)
    assert inference_account(path)["investigation"] == {"reserved": 6, "limit": 6}
    assert inference_account(path)["reader"]["reserved"] == 0


def test_terminal_rejects_unsupported_conclusion():
    frame = {"question": "Question?", "endpoints": [], "pairs": []}
    menu = conclusion_menu([])
    provider = SimpleNamespace(propose=lambda *_: SimpleNamespace(response="Prices caused inflation."))
    assert set(menu) == {"C0"}
    with pytest.raises(ValueError, match="unsupported decision"):
        _select_model(frame, "conclusion", menu, [], provider)


@pytest.fixture(scope="module")
def projected(tmp_path_factory):
    if not CPI_STORE.exists() or not (ROOT / "data/processed/economic.sqlite").exists():
        pytest.skip("Requires the captured CPI and economic stores.")
    path = tmp_path_factory.mktemp("adaptive-inquiry") / "semantic.sqlite"
    project(path=path)
    return path


def test_live_tool_contract_replays_and_delivers_first_result(projected):
    frame = freeze_inquiry("Do Kerala CPI carrot and brinjal changes move together?", [
        "cpi:01.1.7.4.1.03:Kerala", "cpi:01.1.7.2.1.03:Kerala",
        "wpi:1101020115:India",
    ], path=projected)
    initial = action_menu(frame)
    first = next(key for key, action in initial.items() if action["tool"] == "association")
    assert sum(action["tool"] == "association" for action in initial.values()) == 1
    blocked = next(pair for pair in frame["pairs"] if not pair["qualification"]["eligible"])
    assert "geography_must_match_exactly" in blocked["qualification"]["blockers"]
    boundary = action_menu(frame, {"verified": True,
        "action": {"tool": "scope", "target": blocked["handle"]},
        "finding": {"blockers": blocked["qualification"]["blockers"]},
    })
    assert not any(action["tool"] == "methodology" for action in boundary.values())

    def propose(stage):
        def choose(prompt, _schema):
            if stage == "initial":
                assert '"verified_findings":[]' in prompt
                return SimpleNamespace(response=first)
            if stage == "followup":
                assert '"pearson":' in prompt and '"sensitivity_available":true' in prompt
                choices = json.loads(prompt[prompt.index("{"):])["choices"]
                token = next(line.split(":")[0] for line in choices if ": sensitivity " in line)
                return SimpleNamespace(response=token)
            assert '"full_pearson":' in prompt
            return SimpleNamespace(response="C2")
        return SimpleNamespace(propose=choose)

    result = investigate(frame, path=projected, policy="model", provider_factory=propose)
    assert result["status"] == "complete", result
    first, second = result["receipts"]
    assert first["replay"]["fully_verified"] and second["replay"]["fully_verified"]
    assert second["action"]["tool"] == "sensitivity"
    assert result["decisions"][1]["based_on"] == [first["receipt_id"]]
    assert result["conclusion"]["receipt_id"] == second["receipt_id"]
    assert result["graph_version"] == frame["graph_version"]
    with pytest.raises(ValueError, match="frozen"):
        investigate(frame | {"max_tools": 7}, path=projected, policy="deterministic")

    with patch("src.axiom.economic_catalogue.EconomicCatalogue.validate_artifact", return_value=False):
        with pytest.raises(ValueError, match="Pinned source preflight failed"):
            investigate(frame, path=projected, policy="model", provider_factory=propose)
