"""Offline test of the WALL-E 2.0 method (memory/walle2_memory.py): no game, no LLM call.

Synthetic world: smelt fails where the light is 0 and succeeds where it is 14. A learning episode's transitions go
through buffer -> rule induction (a hand-written answer in place of the LLM's) -> code exec -> pruning; then a frozen
episode checks the decision-time block. Also: the success label, the restricted exec, the pruning of a rule that
contradicts a real transition, of one that raises, and of one that covers only correctly predicted transitions.

    /opt/conda/envs/mcagent/bin/python scripts/test_walle2_offline.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import paths  # noqa: E402,F401

import walle2_memory as W  # noqa: E402

GOOD = "For action smelt, if the light where the agent stands is below 8, the action will fail."
GOOD_CODE = '''def expected_rule_code(state, action):
    if action.get("action") != "smelt":
        return "", True, ""
    if state.get("light", 15) < 8:
        return "Smelting fails in the dark (light %d)." % state.get("light"), False, "Go where the light is 8 or more, or place a torch, then smelt."
    return "", True, ""'''
CONTRA = "For action smelt, if the agent is below y 70, the action will fail."  # false: smelt succeeded at y 30 in the light
CONTRA_CODE = '''def expected_rule_code(state, action):
    if action.get("action") == "smelt" and state.get("y", 999) < 70:
        return "Too deep to smelt.", False, "Go up."
    return "", True, ""'''
RAISES = "For action smelt, if the furnace is cold, the action will fail."
RAISES_CODE = '''def expected_rule_code(state, action):
    return "", state["furnace_temperature"] > 0, ""'''
ONLY_CORRECT = "For action craft, if there are no planks, the action will fail."  # true, but the LLM already predicts it
ONLY_CORRECT_CODE = '''def expected_rule_code(state, action):
    if action.get("action") == "craft" and state.get("inventory", {}).get("oak_planks", 0) == 0:
        return "No planks.", False, "Get planks."
    return "", True, ""'''
CODES = {GOOD: GOOD_CODE, CONTRA: CONTRA_CODE, RAISES: RAISES_CODE, ONLY_CORRECT: ONLY_CORRECT_CODE}
calls = []


def fake_llm(system, user, max_tokens, want_json):
    """The LLM's answers, hand-written. As a world model it knows the normal game only: smelt always succeeds, craft
    fails without planks."""
    if system.startswith(W.PREDICT_SYSTEM):
        calls.append("predict")
        d = json.loads(user)
        if d["action"]["action"] == "craft" and not d["state"]["inventory"].get("oak_planks"):
            return json.dumps({"success": False, "feedback": "No planks to craft with.", "suggestion": "Get planks first."})
        return json.dumps({"success": True, "feedback": "", "suggestion": ""})
    if system.startswith("You learn the rules"):
        calls.append("induce")
        return json.dumps({"rules": [GOOD, CONTRA, RAISES, ONLY_CORRECT]})
    if system == W.CODE_SYSTEM:
        calls.append("code")
        rule = user.split("\n")[0][len("Rule: "):]
        return "Here is the function.\n```python\n" + CODES[rule] + "\n```"
    raise AssertionError("unexpected prompt")


def state(light, y=30, **inv):
    return {"y": y, "health": 20.0, "light": light, "can_see_sky": light > 0, "hand": "air", "inventory": inv}


def play(w, cmd, st, outcome, inv1, n, stubborn=False):
    """One turn through the hooks, as vlm_agent.run_task calls them; the re-asked agent equips a torch instead, or,
    stubborn, sends the same command again."""
    notes = []

    def reask(note):
        notes.append(note)
        return (cmd if stubborn else {"type": "equip", "item": "torch"}), "re-asked", "{}"
    ran, _, _ = w.decide(cmd, "", "{}", st, n, reask)
    w.after_turn(n, ran, outcome if ran == cmd else "done", st["inventory"], inv1 if ran == cmd else st["inventory"], n * 10, n * 10 + 5)
    return ran, notes


def main() -> int:
    smelt = {"type": "smelt", "item": "iron_ingot", "n": 1, "fuel": "coal"}
    ore = {"iron_ore": 2, "coal": 2, "furnace": 1}
    # ---- the success label
    A = W.action_of
    assert W.transition_success(A(smelt), "done", ore, {**ore, "iron_ingot": 1}) is True
    assert W.transition_success(A(smelt), "done", ore, ore) is False  # reported done, but nothing came in
    assert W.transition_success(A({"type": "craft", "item": "planks"}), "done", {}, {"oak_planks": 4}) is True
    assert W.transition_success(A({"type": "equip", "item": "torch"}), "failed: no torch", {}, {}) is False
    assert W.transition_success(A({"type": "place", "item": "torch"}), "done", {"torch": 1}, {}) is True
    dig = {"type": "keys", "keys": ["attack"], "steps": 40}
    assert W.transition_success(A(dig), "done", {}, {"cobblestone": 1}) is True
    assert W.transition_success(A(dig), "done", {}, {}) is False
    assert A({"type": "keys", "keys": ["forward"], "steps": 10}) is None and A({"type": "steve", "prompt": "dig"}) is None
    assert W.transition_success(A(smelt), "invalid command: KeyError", ore, ore) is None
    # ---- restricted exec
    for bad in ("import os\ndef expected_rule_code(state, action):\n    return '', True, ''",
                "def expected_rule_code(state, action):\n    return '', open('/etc/passwd').read(), ''",
                "def expected_rule_code(state, action):\n    return ''.__class__, True, ''",
                "def expected_rule_code(state, action):\n    while True:\n        pass",
                "def other(state, action):\n    return '', True, ''"):
        try:
            fn = W.compile_rule(bad)
            W.run_rule(fn, state(0), A(smelt))
            raise AssertionError("accepted: " + bad)
        except W.RuleError:
            pass
    loop = W.compile_rule("def expected_rule_code(state, action):\n    for i in range(10 ** 9):\n        x = i\n    return '', True, ''")
    try:
        W.run_rule(loop, state(0), A(smelt))
        raise AssertionError("endless loop not stopped")
    except W.RuleError as e:
        assert "budget" in str(e)
    assert sys.gettrace() is None
    assert W.run_rule(W.compile_rule(GOOD_CODE), state(0), A(smelt))[1] is False
    assert W.run_rule(W.compile_rule(GOOD_CODE), state(14), A(smelt))[1] is True
    assert W.run_rule(W.compile_rule(GOOD_CODE), state(0), A(dig)) == ("", True, "")  # another action type: success

    with tempfile.TemporaryDirectory() as tmp:
        store = Path(tmp) / "walle2_test.json"
        os.environ.pop("OPTIMUS_VLM_W2_FROZEN", None)
        # ---- learning episode: steps 1, 2 (predict, compare), 3 (induce, code), 4 (prune)
        w = W.WallE2(str(store), "smelt an iron ingot", "test_task", 1, "test", llm=fake_llm)
        n = 0
        for light in (0, 0, 14, 0, 14):  # smelt: fails in the dark, succeeds in the light
            n += 1
            ok = light == 14
            ran, notes = play(w, smelt, state(light, **ore), "done", {**ore, "iron_ingot": 1} if ok else ore, n)
            assert ran == smelt and not notes  # the LLM world model predicts success, no rule yet: nothing is blocked
        n += 1
        ran, notes = play(w, {"type": "craft", "item": "stick", "n": 4}, state(14), "failed: missing material", {}, n, stubborn=True)
        assert ran["type"] == "craft" and len(notes) == W.MAX_REASKS  # the LLM predicts the failure; run after 5 re-asks
        assert not store.exists()  # nothing is written before the episode's end
        w.finish()
        d = json.loads(store.read_text())
        assert len(d["wrong"]) == 3 and all(not t["real"] and t["action"]["action"] == "smelt" for t in d["wrong"])
        assert len(d["correct"]) == 3  # two smelts in the light, the craft without planks
        assert calls.count("induce") == 1 and calls.count("code") == 4
        kept = {r["text"]: r for r in d["rules"]}
        why = {r["text"]: r["why"] for r in d["dropped"]}
        assert list(kept) == [GOOD] and kept[GOOD]["covers"] == 3, kept
        assert "contradicts" in why[CONTRA] and "raises" in why[RAISES] and "only correctly predicted" in why[ONLY_CORRECT], why
        fin = w.events[-1]
        assert fin["ev"] == "finish" and fin["learned"] and len(fin["dropped"]) == 3
        print("learning episode: 6 transitions (3 wrong, 3 correct); 4 rules induced; kept:", list(kept))
        for t, y in why.items():
            print(f"  dropped: {t!r}: {y}")

        # ---- a second learning episode sees the rule: step 5 blocks the smelt in the dark, the re-ask's command runs
        calls.clear()
        w2 = W.WallE2(str(store), "smelt an iron ingot", "test_task2", 2, "test", llm=lambda *a: fake_llm(*a) if a[0].startswith(W.PREDICT_SYSTEM) else "{}")
        ran, notes = play(w2, smelt, state(0, **ore), "done", ore, 1)
        assert ran == {"type": "equip", "item": "torch"} and len(notes) == 1
        assert "NOT EXECUTED" in notes[0] and "Smelting fails in the dark (light 0)" in notes[0] and "place a torch" in notes[0]
        assert w2.turn_note()["blocked"][0]["by"] == d["rules"][0]["id"]
        w2.finish()
        d2 = json.loads(store.read_text())
        assert [r["text"] for r in d2["rules"]] == [GOOD]  # still kept: the old wrong transitions are in the buffer

        # ---- frozen test episode: the store is read only; the block needs no LLM call; 5 re-asks, then the last runs
        os.environ["OPTIMUS_VLM_W2_FROZEN"] = "1"
        before = store.read_bytes()
        calls.clear()
        wf = W.WallE2(str(store), "smelt an iron ingot", "unseen_task", 3, "test", llm=fake_llm)
        assert wf.frozen and len(wf.fns) == 1
        p = wf.predict(state(0, **ore), W.action_of(smelt))
        assert p["success"] is False and p["by"] == d["rules"][0]["id"] and "dark" in p["feedback"] and "torch" in p["suggestion"]
        assert calls == []  # the code rule decided
        p = wf.predict(state(14, **ore), W.action_of(smelt))
        assert p["success"] is True and calls == ["predict"]
        notes = []

        def stubborn(note):  # an agent that keeps proposing the same command
            notes.append(note)
            return smelt, "again", "{}"
        ran, _, _ = wf.decide(smelt, "", "{}", state(0, **ore), 7, stubborn)
        assert ran == smelt and len(notes) == W.MAX_REASKS and len(wf.turn_note()["blocked"]) == W.MAX_REASKS
        wf.after_turn(7, ran, "done", ore, ore, 70, 75)
        ran, _, _ = wf.decide({"type": "keys", "keys": ["forward"], "steps": 10}, "", "{}", state(0), 8, stubborn)
        assert wf.pending is None and len(notes) == W.MAX_REASKS  # a move: no prediction, no re-ask
        wf.finish()
        assert store.read_bytes() == before and wf.events[-1] == {"ev": "finish", "learned": False, "transitions": 1}
        print("frozen episode: smelt at light 0 blocked by the code rule with feedback:", repr(notes[0]))
        print("summary:", wf.summary())
        os.environ.pop("OPTIMUS_VLM_W2_FROZEN", None)
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
