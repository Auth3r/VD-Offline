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
# Native MapPointData v3: ActorLabel -> (LevelData_ID, deterministic NetworkID, ActorName).
BOSS_RETRY_ACTORS: dict[str, tuple[int, int, str]] = {
    "BP_Retry_Northruin01": (1001, 2001, "BP_BossRetry_C_UAID_E89C2536A09FFC5C02_1624748000"),
    "BP_Retry_Northruin02": (1001, 2002, "BP_BossRetry_C_UAID_E89C2536A09F8C6302_1127517679"),
    "BP_Retry_Northruin03": (1001, 2003, "BP_BossRetry_C_UAID_E89C2536A09F8C6302_1920442684"),
    "BP_Retry_Northruin04": (1001, 2004, "BP_BossRetry_C_UAID_E89C2536A09F8D6302_1327780864"),
    "BP_Retry_Northruin05": (1001, 2005, "BP_BossRetry_C_UAID_E89C2536A09F675F02_1716493989"),
    "BP_Retry_IceValley01": (1002, 2006, "BP_BossRetry_C_UAID_E89C2536A09F926302_1384793751"),
    "BP_Retry_IceValley02": (1002, 2007, "BP_BossRetry_C_UAID_E89C2536A09F936302_1136739932"),
    "BP_Retry_IceValley03": (1002, 2008, "BP_BossRetry_C_UAID_E89C2536A09F936302_1695778937"),
    "BP_Retry_IceValley04": (1002, 2009, "BP_BossRetry_C_UAID_E89C2536A09F946302_1086470118"),
    "BP_Retry_IceValley05": (1002, 2010, "BP_BossRetry_C_UAID_E89C2536A09F956302_1197451297"),
    "BP_Retry_IceValley06": (1002, 2011, "BP_BossRetry_C_UAID_E89C2536A09F956302_2132398301"),
}
CAMPSITE_ACTORS: dict[str, tuple[int, int, str]] = {
    "Campsite_Northruin01": (1001, 1001, "BP_Campsite_C_UAID_08BFB84318997C0C02_1765487992"),
    "Campsite_Northruin02": (1001, 1002, "BP_Campsite_C_UAID_08BFB84318997C0C02_1820575994"),
    "Campsite_Northruin03": (1001, 1003, "BP_Campsite_C_UAID_08BFB84318997C0C02_1870924996"),
    "Campsite_Northruin04": (1001, 1004, "BP_Campsite_C_UAID_08BFB8431899850C02_1904662582"),
    "Campsite_Northruin05": (1001, 1005, "BP_Campsite_C_UAID_08BFB8431899850C02_2086469584"),
    "Campsite_Northruin07": (1001, 1006, "BP_Campsite_C_UAID_08BFB8431899890C02_1114154279"),
    "Campsite_Northruin08": (1001, 1007, "BP_Campsite_C_UAID_08BFB8431899890C02_1446676279"),
    "Campsite_Northruin09": (1001, 1008, "BP_Campsite_C_UAID_08BFB8431899890C02_1606427281"),
    "Campsite_Northruin10": (1001, 1009, "BP_Campsite_C_UAID_08BFB8431899890C02_1694774283"),
    "Campsite_Northruin12": (1001, 1010, "BP_Campsite_C_UAID_08BFB8431899890C02_1779534287"),
    "Campsite_Northruin13": (1001, 1011, "BP_Campsite_C_UAID_08BFB8431899890C02_1845285289"),
    "Campsite_Icevalley01": (1002, 1012, "BP_Campsite_C_UAID_08BFB8431899740D02_2107174640"),
    "Campsite_Icevalley02": (1002, 1013, "BP_Campsite_C_UAID_08BFB8431899750D02_1143146818"),
    "Campsite_Icevalley03": (1002, 1014, "BP_Campsite_C_UAID_E89C2537D05B161F02_1176148103"),
    "Campsite_Icevalley04": (1002, 1015, "BP_Campsite_C_UAID_E89C2537D05B181F02_1177263457"),
    "Campsite_Icevalley05": (1002, 1016, "BP_Campsite_C_UAID_E89C2537D05B181F02_1252395459"),
    "Campsite_Icevalley07": (1002, 1017, "BP_Campsite_C_UAID_E89C2537D05B181F02_1481400463"),
    "Campsite_Icevalley09": (1002, 1018, "BP_Campsite_C_UAID_E89C2537D05B181F02_1788675467"),
    "Campsite_Icevalley10": (1002, 1019, "BP_Campsite_C_UAID_E89C2537D05B181F02_1890145469"),
    "Campsite_Icevalley11": (1002, 1020, "BP_Campsite_C_UAID_E89C2537D05B181F02_1965664471"),
    "Campsite_Icevalley12": (1002, 1021, "BP_Campsite_C_UAID_E89C2537D05B181F02_2124804473"),
    "Campsite_Icevalley14": (1002, 1022, "BP_Campsite_C_UAID_E89C2537D05B191F02_1241552653"),
    "Campsite_Icevalley15": (1002, 1023, "BP_Campsite_C_UAID_E89C2537D05B191F02_1380927655"),
    "Campsite_Icevalley16": (1002, 1024, "BP_Campsite_C_UAID_E89C2537D05B191F02_1447437657"),
    "Campsite_Icevalley17": (1002, 1025, "BP_Campsite_C_UAID_E89C2537D05B922102_1890541039"),
}
BOSS_RETRY_BY_NET_ID: dict[tuple[int, int], str] = {
    (lvl, nid): label for label, (lvl, nid, _) in BOSS_RETRY_ACTORS.items()
}
CAMPSITE_BY_NET_ID: dict[tuple[int, int], str] = {
    (lvl, nid): label for label, (lvl, nid, _) in CAMPSITE_ACTORS.items()
}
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
# MapPointData v3 (20261124T191422569296Z), keyed by ActorLabel. IDs are local.
LOOT_ACTORS: dict[str, tuple[int, int, str]] = {
    "BP_LootBoxLarge_Northruin_01": (1001, 3001, "BP_LootBoxLarge_C_UAID_08BFB8431899254302_1857873759"),
    "BP_LootBoxLarge_Northruin_02": (1001, 3002, "BP_LootBoxLarge_C_UAID_08BFB8431899254302_1925302761"),
    "BP_LootBoxSmall_Northruin_01": (1001, 3003, "BP_LootBoxSmall_C_UAID_08BFB8431899254302_1864352760"),
    "BP_LootBoxSmall_Northruin_03": (1001, 3004, "BP_LootBoxSmall_C_UAID_08BFB8431899254302_1937060764"),
    "BP_LootBoxSmall_Northruin_04": (1001, 3005, "BP_LootBoxSmall_C_UAID_08BFB8431899254302_1940790766"),
    "BP_LootBoxSmall_Northruin_05": (1001, 3006, "BP_LootBoxSmall_C_UAID_08BFB8431899254302_1944458767"),
    "BP_LootBoxSmall_Northruin_06": (1001, 3007, "BP_LootBoxSmall_C_UAID_08BFB8431899254302_1946605768"),
    "BP_LootBoxSmall_Northruin_07": (1001, 3008, "BP_LootBoxSmall_C_UAID_08BFB8431899254302_1950828770"),
    "BP_LootBoxSmall_Northruin_08": (1001, 3009, "BP_LootBoxSmall_C_UAID_08BFB8431899254302_1953042771"),
    "BP_LootBoxSmall_Northruin_09": (1001, 3010, "BP_LootBoxSmall_C_UAID_08BFB8431899B34402_1961529807"),
    "BP_LootBoxSmall_Northruin_10": (1001, 3011, "BP_LootBoxSmall_C_UAID_08BFB8431899AA6102_1435350847"),
    "BP_LootItem_Northruin_01": (1001, 3012, "BP_LootItem_C_UAID_E89C25DDD50B244302_1320575609"),
    "BP_LootItem_Northruin_02": (1001, 3013, "BP_LootItem_C_UAID_E89C25DDD50B244302_1400759610"),
    "BP_LootItem_Northruin_03": (1001, 3014, "BP_LootItem_C_UAID_E89C25DDD50B244302_1450266611"),
    "BP_LootItem_Northruin_04": (1001, 3015, "BP_LootItem_C_UAID_E89C25DDD50B264302_1502346991"),
    "BP_LootItem_Northruin_05": (1001, 3016, "BP_LootItem_C_UAID_E89C25DDD50B244302_1876351612"),
    "BP_LootItem_Northruin_06": (1001, 3017, "BP_LootItem_C_UAID_E89C25DDD50B874302_2127446089"),
    "BP_LootItem_Northruin_07": (1001, 3018, "BP_LootItem_C_UAID_E89C25DDD50B264302_1582746993"),
    "BP_LootItem_Northruin_08": (1001, 3019, "BP_LootItem_C_UAID_E89C25DDD50B254302_1124011789"),
    "BP_LootItem_Northruin_09": (1001, 3020, "BP_LootItem_C_UAID_E89C25DDD50B254302_1201844790"),
    "BP_LootItem_Northruin_10": (1001, 3021, "BP_LootItem_C_UAID_E89C25DDD50B834302_1566144350"),
    "BP_LootItem_Northruin_11": (1001, 3022, "BP_LootItem_C_UAID_E89C25DDD50B254302_2127379808"),
    "BP_LootItem_Northruin_12": (1001, 3023, "BP_LootItem_C_UAID_E89C25DDD50B254302_1262452791"),
    "BP_LootItem_Northruin_13": (1001, 3024, "BP_LootItem_C_UAID_E89C25DDD50B254302_1410481794"),
    "BP_LootItem_Northruin_14": (1001, 3025, "BP_LootItem_C_UAID_E89C25DDD50B264302_1305746986"),
    "BP_LootItem_Northruin_15": (1001, 3026, "BP_LootItem_C_UAID_E89C25DDD50B264302_1317056987"),
    "BP_LootItem_Northruin_16": (1001, 3027, "BP_LootItem_C_UAID_E89C25DDD50B254302_1577107798"),
    "BP_LootItem_Northruin_17": (1001, 3028, "BP_LootItem_C_UAID_E89C25DDD50B254302_1629781799"),
    "BP_LootItem_Northruin_18": (1001, 3029, "BP_LootItem_C_UAID_E89C25DDD50B254302_1644398800"),
    "BP_LootItem_Northruin_19": (1001, 3030, "BP_LootItem_C_UAID_E89C25DDD50B254302_1657950801"),
    "BP_LootItem_Northruin_20": (1001, 3031, "BP_LootItem_C_UAID_E89C25DDD50B264302_1383875990"),
    "BP_LootItem_Northruin_21": (1001, 3032, "BP_LootItem_C_UAID_E89C25DDD50B854302_1602811721"),
    "BP_LootItem_Northruin_22": (1001, 3033, "BP_LootItem_C_UAID_E89C25DDD50B254302_1907291805"),
    "BP_LootItem_Northruin_23": (1001, 3034, "BP_LootItem_C_UAID_E89C25DDD50B254302_1937889806"),
    "BP_LootItem_Northruin_24": (1001, 3035, "BP_LootItem_C_UAID_E89C25DDD50B834302_1138375347"),
    "BP_LootItem_Northruin_25": (1001, 3036, "BP_LootItem_C_UAID_E89C25DDD50B264302_1375562989"),
    "BP_LootItem_Northruin_26": (1001, 3037, "BP_LootItem_C_UAID_E89C25DDD50B264302_1621250994"),
    "BP_LootItem_Northruin_27": (1001, 3038, "BP_LootItem_C_UAID_E89C25DDD50B264302_1341700988"),
    "BP_LootItem_Northruin_28": (1001, 3039, "BP_LootItem_C_UAID_E89C25DDD50B864302_2068507904"),
    "BP_LootItem_Northruin_29": (1001, 3040, "BP_LootItem_C_UAID_E89C25DDD50B864302_1821280903"),
    "BP_Chest_Large_L2_1R_1": (1002, 3041, "BP_LargeChest_C_UAID_E89C2537D05B903702_1624248920"),
    "BP_Chest_Large_L2_2R_1": (1002, 3042, "BP_LargeChest_C_UAID_E89C2537D05BD53702_1524694070"),
    "BP_Chest_Small_L2_1R_1": (1002, 3043, "BP_SmallChest_C_UAID_E89C2537D05B903702_2072647921"),
    "BP_Chest_Small_L2_1R_2": (1002, 3044, "BP_SmallChest_C_UAID_E89C2537D05BD43702_1944090891"),
    "BP_Chest_Small_L2_2R_1": (1002, 3045, "BP_SmallChest_C_UAID_E89C2537D05BD43702_2022438892"),
    "BP_Chest_Small_L2_2R_2": (1002, 3046, "BP_LootBoxSmall_C_UAID_107C61B3350B7D4302_1108329295"),
    "BP_Chest_Small_L2_3R_1": (1002, 3047, "BP_SmallChest_C_UAID_E89C2537D05BD53702_1677745071"),
    "BP_Chest_Small_L2_3R_2": (1002, 3048, "BP_SmallChest_C_UAID_E89C2537D05BD53702_1867584073"),
    "BP_Chest_Small_L2_3R_3": (1002, 3049, "BP_SmallChest_C_UAID_E89C2537D05BD73702_1821695427"),
    "BP_Chest_Small_L2_3R_4": (1002, 3050, "BP_SmallChest_C_UAID_E89C2537D05BD73702_1919559428"),
    "BP_Chest_Small_L2_3R_5": (1002, 3051, "BP_SmallChest_C_UAID_E89C2537D05BD73702_2006645429"),
    "BP_LootItem_L2_1R_1": (1002, 3052, "BP_LootItem_C_UAID_107C61B3350B8D4202_1606737019"),
    "BP_LootItem_L2_1R_10": (1002, 3053, "BP_LootItem_C_UAID_E89C25DDD50B794302_1995576911"),
    "BP_LootItem_L2_1R_2": (1002, 3054, "BP_LootItem_C_UAID_E89C2537D05B913702_1572638098"),
    "BP_LootItem_L2_1R_3": (1002, 3055, "BP_LootItem_C_UAID_107C61B3350B8F4202_1550716372"),
    "BP_LootItem_L2_1R_4": (1002, 3056, "BP_LootItem_C_UAID_E89C25DDD50B764302_1923530378"),
    "BP_LootItem_L2_1R_5": (1002, 3057, "BP_LootItem_C_UAID_107C61B3350B904202_1675512554"),
    "BP_LootItem_L2_1R_6": (1002, 3058, "BP_LootItem_C_UAID_E89C25DDD50B764302_2077361379"),
    "BP_LootItem_L2_1R_7": (1002, 3059, "BP_LootItem_C_UAID_E89C25DDD50B794302_1822282908"),
    "BP_LootItem_L2_1R_8": (1002, 3060, "BP_LootItem_C_UAID_107C61B3350B934202_1349986077"),
    "BP_LootItem_L2_1R_9": (1002, 3061, "BP_LootItem_C_UAID_E89C25DDD50B794302_1849509909"),
    "BP_LootItem_L2_2R_1": (1002, 3062, "BP_LootItem_C_UAID_107C61B3350B934202_2126517080"),
    "BP_LootItem_L2_2R_10": (1002, 3063, "BP_LootItem_C_UAID_E89C25DDD50B7A4302_1214968090"),
    "BP_LootItem_L2_2R_11": (1002, 3064, "BP_LootItem_C_UAID_E89C2537D05BB83902_2145026077"),
    "BP_LootItem_L2_2R_12": (1002, 3065, "BP_LootItem_C_UAID_107C61B3350BD34202_1326494341"),
    "BP_LootItem_L2_2R_13": (1002, 3066, "BP_LootItem_C_UAID_E89C25DDD50B7A4302_1523207092"),
    "BP_LootItem_L2_2R_2": (1002, 3067, "BP_LootItem_C_UAID_E89C25DDD50B7A4302_1098892088"),
    "BP_LootItem_L2_2R_3": (1002, 3068, "BP_LootItem_C_UAID_E89C2537D05BB83902_1900315076"),
    "BP_LootItem_L2_2R_4": (1002, 3069, "BP_LootItem_C_UAID_E89C2537D05BB83902_1892715075"),
    "BP_LootItem_L2_2R_5": (1002, 3070, "BP_LootItem_C_UAID_E89C2537D05BB83902_1859493074"),
    "BP_LootItem_L2_2R_6": (1002, 3071, "BP_LootItem_C_UAID_E89C25DDD50B7A4302_1126622089"),
    "BP_LootItem_L2_2R_7": (1002, 3072, "BP_LootItem_C_UAID_E89C25DDD50B794302_1902663910"),
    "BP_LootItem_L2_2R_8": (1002, 3073, "BP_LootItem_C_UAID_107C61B3350BCC4202_1747441108"),
    "BP_LootItem_L2_2R_9": (1002, 3074, "BP_LootItem_C_UAID_107C61B3350BD34202_1237592339"),
    "BP_LootItem_L2_3R_1": (1002, 3075, "BP_LootItem_C_UAID_E89C2537D05BD53702_1765244072"),
    "BP_LootItem_L2_3R_10": (1002, 3076, "BP_LootItem_C_UAID_E89C25DDD50B7A4302_1547885093"),
    "BP_LootItem_L2_3R_11": (1002, 3077, "BP_LootItem_C_UAID_107C6179077A244302_1866778595"),
    "BP_LootItem_L2_3R_12": (1002, 3078, "BP_LootItem_C_UAID_107C6179077A254302_1096720773"),
    "BP_LootItem_L2_3R_13": (1002, 3079, "BP_LootItem_C_UAID_E89C25DDD50B7A4302_1960548098"),
    "BP_LootItem_L2_3R_14": (1002, 3080, "BP_LootItem_C_UAID_107C6179077A244302_2058491596"),
    "BP_LootItem_L2_3R_2": (1002, 3081, "BP_LootItem_C_UAID_E89C2537D05BD43702_1502244890"),
    "BP_LootItem_L2_3R_3": (1002, 3082, "BP_LootItem_C_UAID_E89C25DDD50B7A4302_1591756094"),
    "BP_LootItem_L2_3R_4": (1002, 3083, "BP_LootItem_C_UAID_E89C2537D05BD73702_1626336426"),
    "BP_LootItem_L2_3R_5": (1002, 3084, "BP_LootItem_C_UAID_107C61B3350B934202_1255233076"),
    "BP_LootItem_L2_3R_6": (1002, 3085, "BP_LootItem_C_UAID_E89C2537D05BB83902_1475289071"),
    "BP_LootItem_L2_3R_7": (1002, 3086, "BP_LootItem_C_UAID_107C61B3350BCE4202_1212944466"),
    "BP_LootItem_L2_3R_8": (1002, 3087, "BP_LootItem_C_UAID_E89C2537D05BB83902_1539365072"),
    "BP_LootItem_L2_3R_9": (1002, 3088, "BP_LootItem_C_UAID_E89C25DDD50B7A4302_1798768097"),
}
LOOT_BY_NET_ID = {(level, net): label for label, (level, net, _) in LOOT_ACTORS.items()}

# Existing offline northern ruins drops, once per pickup.
RUINS_LOOT_ROTATION = (
    ((40202008, 2), (30301001, 2), (90101001, 1)),
    ((40202002, 2), (20101003, 1), (30301001, 1)),
    ((40202008, 2), (40202009, 1), (90101001, 1)),
    ((40202002, 1), (40202008, 1), (30301001, 2)),
)

# Offline rotation from DT_RewardData rows 703-706, 722-723 and 787-788.
# Materials use set 205001000 and ITEM_ABILITY_POINT uses 205003000/205004000.
RETRY_BOSS_LOOT_ROTATION = {
    1001: (
        ((30101001, 1010), (50101001, 695), (40202008, 3), (30301001, 10), (90101001, 1)),
        ((30101001, 1061), (50101001, 765), (40202002, 2), (40202009, 1), (90101001, 1)),
    ),
    1002: (
        ((30101001, 1230), (50101001, 1023), (40202008, 3), (30301001, 10), (90101001, 2)),
        ((30101001, 1201), (50101001, 975), (40202002, 2), (40202009, 1), (90101001, 2)),
    ),
}

ICEVALLEY_CHEST_LOOT_ROTATION = (
    ((30101001, 50), (40202008, 1), (30301001, 1)),
    ((40202002, 1), (20101003, 1)),
    ((40202009, 1), (90101001, 1)),
    ((40202008, 1), (30301001, 6)),
)

PHASE_CLEAR_BLUEPRINTS = {
    110104070: 40201001, 110106090: 40201002, 110111080: 40201003, 110111130: 40201004,
}
MISSION_CLEAR_BLUEPRINT = 40201005

# Unlock items and levels are extracted. Only array sizes survived in the dump,
# so products and costs below are offline choices using obtainable materials.
WEAPON_RECIPES = {int(k): v for k, v in json.loads(
    (DATA / "weapon_crafting.json").read_text(encoding="utf-8")
).items()}
_WEAPON_PRODUCTS = {
    1: (10201002, 10201015, 10201016, 10201017, 10201018),
    2: (10201004, 10201011, 10201012, 10201013, 10201014),
    3: (10201006, 10201019, 10201020, 10201021, 10201022),
    4: (10201008, 10201023, 10201024, 10201025, 10201026),
}
for _recipe in WEAPON_RECIPES.values():
    _tier = _recipe["unlock_item"] - 40201000
    _char = _recipe["character_type"]
    _recipe["results"] = [(_WEAPON_PRODUCTS[_char][_tier - 1], 1)]
    if _char == 2:
        _recipe["results"].append(((10202002, 10202005, 10202006, 10202007, 10202008)[_tier - 1], 1))
    _recipe["materials"] = [(30101001, 50 * _tier), (40202008, _tier), (40202002, 1)]
    _recipe["upgrade_materials"] = {
        stage: [(30101001, 50 * int(stage)), (40202008, int(stage)), (40202002, 1), (40202009, 1)]
        for stage in _recipe["levels"]
    }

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
