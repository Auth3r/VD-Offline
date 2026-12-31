"""Static Story rule loader (110101..110112) and pure cause matcher."""
import json
from pathlib import Path
from typing import Any

from vd_server import DATA
from vd_server.errors import AmbiguousGameplayEvent


RIFT_LABEL = "BP_Retry_Northruin01"
RIFT_DATA_ID = 1  # DT_RetryBossData, CombatNPCID 13019907
# DT_RetryBossData.ActorLabel -> (ID, CombatNPCID).
RETRY_BOSSES = {
    RIFT_LABEL: (RIFT_DATA_ID, 13019907),
    "BP_Retry_Northruin02": (2, 13019903),
    "BP_Retry_Northruin03": (3, 13019905),
    "BP_Retry_Northruin04": (4, 13019901),
    "BP_Retry_Northruin05": (5, 14019901),
    "BP_Retry_IceValley01": (6, 23029905),
    "BP_Retry_IceValley02": (7, 23029901),
    "BP_Retry_IceValley03": (8, 23029903),
    "BP_Retry_IceValley04": (9, 143029901),
    "BP_Retry_IceValley05": (10, 23029907),
    "BP_Retry_IceValley06": (11, 24029901),
}
RETRY_IDS = {label: row[0] for label, row in RETRY_BOSSES.items()}
# DT_MissionData_InstanceBattle.LevelData_ID and the two DT_MapPointData
# SA01_SP_TribeBoss rows' AICharacterID. These are not network object IDs.
MISSION_LEVELS = {1: 1501, 2: 1502}
MISSION_BOSSES = {1501: 2004020101, 1502: 2004030101}
# Non-retry boss spawns in MapPointData v3 joined to BattlePassMissionData.
# Ice Valley's Ibaik (23020301) has no matching story goal.
FIELD_BOSSES = {
    1001: {13010101, 13010201, 13010301, 13010303, 14010301},
    1002: {23020101, 23020201, 23020301, 143020301, 23020303, 24020301},
}
# MapPointData.AICharacterID joined with CombatNPCData rows of category 1
# whose tags explicitly identify a Normal variant. Excludes elites and bosses.
NORMAL_NPCS = {
    1001: {11010101, 11010103, 11010201, 11010203, 11010301, 11010303, 81010101, 81010201, 81010301},
    1002: {21020101, 21020103, 21020105, 21020201, 21020203, 21020205, 21020301, 21020303,
           21020305, 91020101, 91020301, 101020101, 101020301},
}
# Current MapPointData v3, exact ActorLabel -> (LevelData_ID, LootingObjectData).
# Two different labels share a template, so an object is keyed by its label.
LOOT_OBJECTS = json.loads((DATA / "loot_objects.json").read_text(encoding="utf-8"))

# Existing offline northern ruins drops, used only once a named pickup is confirmed.
RUINS_LOOT_ROTATION = (
    ((40202008, 2), (30301001, 2), (90101001, 1)),
    ((40202002, 2), (20101003, 1), (30301001, 1)),
    ((40202008, 2), (40202009, 1), (90101001, 1)),
    ((40202002, 1), (40202008, 1), (30301001, 2)),
)

# Extracted scalar fields only. The retained array headers do not contain
# crafting ingredients, recipe products or the items paid for a BP tier.
WEAPON_RECIPES = {int(k): v for k, v in json.loads(
    (DATA / "weapon_crafting.json").read_text(encoding="utf-8")
).items()}
BATTLE_PASS = json.loads((DATA / "battle_pass.json").read_text(encoding="utf-8"))
PASS_MISSIONS = {int(k): v for k, v in BATTLE_PASS["missions"].items()}
PASS_TIERS = {int(k): v for k, v in BATTLE_PASS["tiers"].items()}
PASS_OBJECTIVES: dict[tuple[int, str], list[int]] = {}
for _id, _mission in PASS_MISSIONS.items():
    for _arg in _mission["args"] or [""]:
        PASS_OBJECTIVES.setdefault((_mission["command"], _arg), []).append(_id)
FINAL_PHASE = 110112020
STORY_LEVELS = {
    110101: 2001, 110102: 1001, 110103: 2001, 110104: 1001,
    110105: 2001, 110106: 1001, 110107: 2001, 110108: 2001,
    110109: 1001, 110110: 2001, 110111: 1002, 110112: 2001,
}

# Explicit offline routes exercised by verify_e5_mainline and
# verify_rift_and_icevalley. The phase table has no Next field. Never attach
# a new phase by numerical order or by its UI TargetPhase_OptionID.
# Chapter 110102 keeps its separate guarded rules and disabled branches.
LOCAL_CHAPTER_PHASES = {
    110101: (110101010, 110101020, 110101030, 110101040, 110101050, 110101060,
             110101065, 110101070, 110101080, 110101085, 110101090, 110101100,
             110101110, 110101120, 110101130, 110101140, 110101150),
    110103: (110103010, 110103012, 110103014, 110103015, 110103020, 110103025,
             110103030, 110103040, 110103045, 110103050, 110103060, 110103070,
             110103080, 110103090),
    110104: (110104010, 110104020, 110104030, 110104040, 110104050, 110104070,
             110104075, 110104080),
    110105: (110105010, 110105015, 110105020, 110105030, 110105035, 110105037,
             110105040, 110105050, 110105060, 110105070, 110105080, 110105090),
    110106: (110106010, 110106020, 110106030, 110106040, 110106050, 110106055,
             110106056, 110106057, 110106060, 110106065, 110106070, 110106080,
             110106090, 110106095, 110106100),
    110107: (110107010, 110107015, 110107020, 110107030, 110107040, 110107050,
             110107060, 110107070),
    110108: (110108010, 110108015, 110108017, 110108020, 110108030),
    110109: (110109010, 110109015, 110109020),
    110110: (110110010, 110110015, 110110020, 110110025, 110110030, 110110040),
    110111: (110111010, 110111020, 110111030, 110111040, 110111050, 110111060,
             110111070, 110111080, 110111090, 110111100, 110111110, 110111120,
             110111130, 110111140),
    110112: (110112010, 110112015, FINAL_PHASE),
}

# ContentsUnlockData.ID joined to AchievementsData.ID, not the UI Type.
TOWN_ARRIVAL_UNLOCKS = (1, 2, 3, 4, 5, 7, 11, 12, 15, 21)
PHASE_CLEAR_CONTENT_UNLOCKS: dict[int, tuple[int, ...]] = {
    110101090: (20,),
    110101140: (10,),
    110102040: (6,),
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
        self.edges_by_from = {
            pid: self.edges_by_ref[rule["successor_edge_ref"]]
            for pid, rule in self.rules_by_phase.items() if rule["successor_edge_ref"] is not None
        }
        self.guards_by_ref: dict[str, dict[str, Any]] = dict(book.get("guards", {}))
        self._load_catalog_chapters()

    def _load_catalog_chapters(self) -> None:
        cat = json.loads((DATA / "story_catalog.json").read_text(encoding="utf-8"))
        stories = cat["StoryLineData"]
        phases_data = cat["StoryLinePhaseData"]
        goals_data = cat["StoryLineGoalData"]

        next_by_prev_phase: dict[int, int] = {}
        for sid in STORY_LEVELS:
            srow = stories[str(sid)]
            self.story_starts[sid] = int(srow["StartPhase_ID"])
            prev_pid = int(srow.get("PreviousPhase_OptionID") or 0)
            if prev_pid:
                if prev_pid in next_by_prev_phase:
                    raise ValueError(f"Conflicting chapter transitions from {prev_pid}")
                next_by_prev_phase[prev_pid] = sid

        for sid, route in LOCAL_CHAPTER_PHASES.items():
            if route[0] != self.story_starts[sid]:
                raise ValueError(f"Wrong entry phase for story {sid}")
            for idx, pid in enumerate(route):
                prow = phases_data[str(pid)]
                if int(prow["StoryLine_ID"]) != sid or int(prow["ID"]) != pid or pid in self.rules_by_phase:
                    raise ValueError(f"Invalid offline phase {pid} in story {sid}")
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
                if idx + 1 < len(route):
                    next_pid = route[idx + 1]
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
            raise AmbiguousGameplayEvent("Duplicate exact cause matches in one decoded frame")
        found = index
    return found
