"""Static Story rule loader (110101..110112) and pure cause matcher."""
import json
from pathlib import Path
from typing import Any

from vd_server import DATA


PHASE_CLEAR_CONTENT_UNLOCKS: dict[int, tuple[int, ...]] = {
    110101090: (20,),
    110105035: (17,),
    110105040: (14,),
    110105080: (16,),
    110110015: (19,),
    110110030: (13,),
}


def _goal_cause_from_row(goal: dict[str, Any]) -> dict[str, Any]:
    cmd = int(goal["Goal_Command"])
    arg1 = goal["Goal_Arg1"]
    if cmd == 1:
        return {
            "type_id": 0x003EBF40,
            "kind": "EnemyKill",
            "base_type": 1,
            "command": 1,
            "params": {"monster_id": int(arg1)},
        }
    if cmd == 6:
        return {
            "type_id": 0xBD001837,
            "kind": "EnterLevel",
            "base_type": 6,
            "command": 6,
            "params": {"level_id": int(arg1)},
        }
    if cmd == 7:
        return {
            "type_id": 0x37DDF916,
            "kind": "EnterTrigger",
            "base_type": 7,
            "command": 7,
            "params": {"world_object_id": str(arg1)},
        }
    if cmd == 8:
        return {
            "type_id": 0x37DDF916,
            "kind": "InteractObject",
            "base_type": 11,
            "command": 8,
            "params": {"world_object_id": str(arg1)},
        }
    if cmd == 12:
        return {
            "type_id": 0xC76DCBD7,
            "kind": "EndDialogue",
            "base_type": 13,
            "command": 12,
            "params": {"dialogue_id": int(arg1)},
        }
    if cmd == 13:
        return {
            "type_id": 0x905C0365,
            "kind": "EndLevelSequence",
            "base_type": 14,
            "command": 13,
            "params": {"sequence_name": str(arg1)},
        }
    raise ValueError(f"Unsupported Goal_Command={cmd} for goal {goal.get('ID')}")


class StoryRules:
    """Loaded once at startup from story_110102_rules.json + story_catalog.json."""

    def __init__(self, path: Path | None = None):
        rules_path = path or (DATA / "story_110102_rules.json")
        book = json.loads(rules_path.read_text(encoding="utf-8"))
        self.story_line: int = book["story_line"]
        self.story_starts: dict[int, int] = {110102: 110102010}
        self.rules_by_phase: dict[int, dict[str, Any]] = {}
        for r in book["rules"]:
            rule = dict(r)
            rule["goals"] = [{"goal_id": rule["goal_id"], "cause": rule["cause"]}]
            rule["handoff_to_story"] = 110103 if rule["phase_id"] == 110102090 else None
            self.rules_by_phase[rule["phase_id"]] = rule

        self.edges_by_ref: dict[str, dict[str, Any]] = {
            e["edge_ref"]: e for e in book["edges"]
        }
        self.edges_by_from: dict[int, dict[str, Any]] = {
            e["from_phase_id"]: e for e in book["edges"]
        }
        self.guards_by_ref: dict[str, dict[str, Any]] = dict(book.get("guards", {}))
        self._load_catalog_chapters()

    def _load_catalog_chapters(self) -> None:
        cat = json.loads((DATA / "story_catalog.json").read_text(encoding="utf-8"))
        stories = cat["StoryLineData"]
        phases_data = cat["StoryLinePhaseData"]
        goals_data = cat["StoryLineGoalData"]

        next_by_prev_phase: dict[int, int] = {}
        for srow in stories.values():
            sid = int(srow["ID"])
            if 110101 <= sid <= 110112 and sid != 110102:
                self.story_starts[sid] = int(srow["StartPhase_ID"])
            prev_pid = int(srow.get("PreviousPhase_OptionID") or 0)
            if prev_pid:
                next_by_prev_phase[prev_pid] = sid

        phases_by_story: dict[int, list[dict[str, Any]]] = {}
        for prow in phases_data.values():
            sid = int(prow["StoryLine_ID"])
            if 110101 <= sid <= 110112 and sid != 110102:
                phases_by_story.setdefault(sid, []).append(prow)

        for sid, phase_list in sorted(phases_by_story.items()):
            ordered = sorted(phase_list, key=lambda p: int(p["ID"]))
            for idx, prow in enumerate(ordered):
                pid = int(prow["ID"])
                goal_ids = [int(prow["Goal1_ID"])]
                g2 = int(prow.get("Goal2_OptionID") or 0)
                if g2:
                    goal_ids.append(g2)
                goals = [
                    {
                        "goal_id": gid,
                        "cause": _goal_cause_from_row(goals_data[str(gid)]),
                    }
                    for gid in goal_ids
                ]
                edge_ref: str | None = None
                if idx + 1 < len(ordered):
                    next_pid = int(ordered[idx + 1]["ID"])
                    edge_ref = f"edge_{pid}_{next_pid}"
                    edge = {
                        "edge_ref": edge_ref,
                        "from_phase_id": pid,
                        "to_phase_id": next_pid,
                        "enabled": True,
                        "guard_ref": None,
                    }
                    self.edges_by_ref[edge_ref] = edge
                    self.edges_by_from[pid] = edge
                self.rules_by_phase[pid] = {
                    "phase_id": pid,
                    "story_line": sid,
                    "goal_id": goals[0]["goal_id"],
                    "cause": goals[0]["cause"],
                    "goals": goals,
                    "completion_mode": "match_only_frozen_armed_current_activity",
                    "successor_edge_ref": edge_ref,
                    "handoff_to_story": next_by_prev_phase.get(pid) if edge_ref is None else None,
                }

    @classmethod
    def load(cls, path: Path | None = None) -> "StoryRules":
        return cls(path)


def match_cause(cause: dict[str, Any], facts: list[dict[str, Any]]) -> int | None:
    """Return the unique matching fact index, None if absent, or raise on duplicate matches."""
    if type(cause) is not dict or type(facts) is not list:
        raise ValueError("Exact cause dict and decoded facts list required")
    cause_type_id = cause.get("type_id")
    cause_kind = cause.get("kind")
    cause_base = cause.get("base_type")
    params = cause.get("params")
    if (
        type(cause_type_id) is not int
        or not 0 < cause_type_id <= 0xFFFFFFFF
        or type(cause_kind) is not str
        or type(cause_base) is not int
        or type(params) is not dict
    ):
        raise ValueError("Malformed rule cause")

    found: int | None = None
    for index, fact in enumerate(facts):
        if type(fact) is not dict:
            raise ValueError("Each decoded fact must be a dict")
        if (
            fact.get("kind") != cause_kind
            or type(fact.get("base_type")) is not int
            or fact["base_type"] != cause_base
        ):
            continue
        fact_type = fact.get("type_id")
        if "type_id" in fact and type(fact_type) is not int:
            continue
        if "typed_hash" in fact:
            tag = fact["typed_hash"]
            if type(tag) is not str or not tag.startswith("0x"):
                continue
            try:
                parsed_tag = int(tag, 16)
            except ValueError:
                continue
            if "type_id" in fact and parsed_tag != fact_type:
                raise ValueError("Decoded fact type_id and typed_hash disagree")
            fact_type = parsed_tag
        if fact_type != cause_type_id:
            continue
        if not all(
            key in fact and type(fact[key]) is type(val) and fact[key] == val
            for key, val in params.items()
        ):
            continue
        if found is not None:
            raise ValueError("Duplicate exact cause matches in one decoded frame")
        found = index
    return found
