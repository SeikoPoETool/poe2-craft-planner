"""Game rules and names in one place: what changes with a PoE2 patch (currency, omens, bones, affix limits,
item classes, trade categories, poe.ninja sections). craft.py and server.py import everything from here.

On a patch day go through this file first (see docs/PATCH_DAY.md). Mod pools, tiers and essences are NOT here:
they come from Path of Building (engine/pob2), spawn weights and Alloy mods from poe2db (tools/update_poe2db.py).
"""

import datetime as _dt
import os as _os

# ---------------------------------------------------------------- game version
# 1.0.0 "Conquerors of Wraeclast" (launch 11.12.2026): the crafting rules below are the 1.0 ones (official patch notes,
# pathofexile2.com/community/patch-notes) — on by default already before launch, at the player's request.
# POE_RULES=0.5 brings back the 0.5 rules (comparisons, tests)
PATCH_1_0 = _dt.datetime(2026, 12, 11, 20, 0, tzinfo=_dt.timezone.utc)
RULES = _os.environ.get("POE_RULES") or "1.0"
V1 = RULES.startswith("1")

# default league (tests/regress.py prices); the UI has its own field, filled from the trade site's league list.
# The new league has no prices before it starts
DEFAULT_LEAGUE = "Conquerors of Wraeclast" if _dt.datetime.now(_dt.timezone.utc) >= PATCH_1_0 else "Forbidden Rites"

# ---------------------------------------------------------------- affix limits and other hard rules
AFFIX_MAX = {"P": 3, "S": 3}       # a rare item: 3 prefixes + 3 suffixes (Serle's Triumph rune: +1 suffix)
CRAFTED_MAX = 1                    # crafted mods (essence / Alloy); Astrid's Creativity rune: +1
FRACTURE_MIN_MODS = 4              # Fracturing Orb needs a rare with at least this many mods (1.0: fracturable mods)...
# ...or (before 1.0) 3 + an unrevealed desecrated mod (it is never the one fractured). 1.0: "Fracturing Orbs can now only
# be used on a Rare item with at least 4 Fracturable Modifiers", "Desecrated Modifiers now state that they cannot be
# Fractured" — the bone trick is gone, and a revealed desecrated mod is neither counted nor picked either
FRACTURE_MIN_MODS_BONE = None if V1 else 3
DES_FRACTURABLE = not V1           # a revealed desecrated mod can be the one the Fracturing Orb locks
# 1.0: "Essence of the Breach now applies +20% to Maximum Quality as a Fractured Modifier" — it stays on the item for good
# (no crafted mod or cleanup replaces it later): the 40% catalyst quality costs a slot of that side
BREACH_FRACTURED = V1
ANCIENT_BONE_FLOOR = 40            # Ancient bones reveal only mods of level >= 40 (Preserved: no floor)

# ---------------------------------------------------------------- item classes (Path of Building names)
PAGE = {"Gloves": "Gloves", "Helmet": "Helmets", "Body Armour": "Body_Armours", "Boots": "Boots", "Shield": "Shields",
        "Buckler": "Bucklers", "Focus": "Foci", "Quiver": "Quivers", "Ring": "Rings", "Amulet": "Amulets", "Belt": "Belts",
        "Wand": "Wands", "Staff": "Staves", "Warstaff": "Quarterstaves", "Sceptre": "Sceptres", "Bow": "Bows",
        "Crossbow": "Crossbows", "Spear": "Spears", "Flail": "Flails", "Talisman": "Talismans", "Dagger": "Daggers",
        "Claw": "Claws", "One Hand Sword": "One_Hand_Swords", "Two Hand Sword": "Two_Hand_Swords",
        "One Hand Axe": "One_Hand_Axes", "Two Hand Axe": "Two_Hand_Axes", "One Hand Mace": "One_Hand_Maces",
        "Two Hand Mace": "Two_Hand_Maces",
        # 1.0 splits shields into Tower Shields, Crest Shields and Targes (Bucklers stay): used only if Path of Building
        # names them as classes of their own (page names as poe2db is expected to use; check on patch day)
        "Tower Shield": "Tower_Shields", "Crest Shield": "Crest_Shields", "Targe": "Targes",
        "Trap": "Traps"}  # 1.0: the Shadow's two-hand weapon (Path of Building type TrapTool)
GONE_BASES = {"Stout Crossbow"} if V1 else set()  # 1.0: can no longer be obtained — not offered as a base to craft
ATTR = ("str_dex_int", "str_dex", "str_int", "dex_int", "str", "dex", "int")

JEWELLERY = {"Ring", "Amulet", "Belt"}
SHIELDS = {"Shield", "Buckler", "Tower Shield", "Crest Shield", "Targe"}
ARMOUR = {"Helmet", "Body Armour", "Gloves", "Boots", "Focus"} | SHIELDS

# ---------------------------------------------------------------- currency, omens, bones, runes (exact in-game names)
Q_RU = {"": "обычный", "Greater": "Greater", "Perfect": "Perfect"}
CUR = {
    "transmute": {"": "Orb of Transmutation", "Greater": "Greater Orb of Transmutation", "Perfect": "Perfect Orb of Transmutation"},
    "augment": {"": "Orb of Augmentation", "Greater": "Greater Orb of Augmentation", "Perfect": "Perfect Orb of Augmentation"},
    "regal": {"": "Regal Orb", "Greater": "Greater Regal Orb", "Perfect": "Perfect Regal Orb"},
    "exalt": {"": "Exalted Orb", "Greater": "Greater Exalted Orb", "Perfect": "Perfect Exalted Orb"},
    "chaos": {"": "Chaos Orb", "Greater": "Greater Chaos Orb", "Perfect": "Perfect Chaos Orb"},
}
FLOOR = {
    "transmute": {"": 0, "Greater": 44, "Perfect": 70}, "augment": {"": 0, "Greater": 44, "Perfect": 70},
    "regal": {"": 0, "Greater": 35, "Perfect": 50}, "exalt": {"": 0, "Greater": 35, "Perfect": 50},
    "chaos": {"": 0, "Greater": 35, "Perfect": 50},
}
# 1.0, Conquerors of Wraeclast: Forgemarks. A mark takes the place of a modifier of your choice; at the Forgemaster's
# Bench every mark of the item turns at once into a random *fractured* modifier from the pool the item could normally
# roll (Greater / Perfect: modifier level >= 35 / 50). No limit of marks, but an item that already has a fractured
# modifier takes none. An Upgrading Forgemark ("up") keeps its modifier and raises it by one tier. (Game keyword texts.)
# Assumed, not stated by the game: the new modifier is of the same affix type as the marked one, the item has to be rare,
# an upgraded modifier is fractured too.
# Bloodmarks (Bloodvials: one per item, a suffix, an exclusive Bloodforged modifier) are not modelled: their pool is unknown
FORGE = {"weapon": {"": "Crimson Iron", "Greater": "Sanguine Iron", "Perfect": "Sovereign Iron", "up": "Crimson Copper"},
         "armour": {"": "Scarlet Hide", "Greater": "Incurable Hide", "Perfect": "Undying Hide", "up": "Crimson Leather"},
         "jewellery": {"": "Vermilion Gold", "Greater": "Auric Gold", "Perfect": "Eternal Gold", "up": "Crimson Silver"}} if V1 else {}
FLOOR["forge"] = {"": 0, "Greater": 35, "Perfect": 50}
BENCH = "Forgemaster's Bench"
PUTREF, ALCHEMY = "Omen of Putrefaction", "Orb of Alchemy"
BASES = ("Белая база", "Ваш предмет")  # priced by the base price field, not by poe.ninja
OMEN = {
    "exalt": {"P": "Omen of Sinistral Exaltation", "S": "Omen of Dextral Exaltation"},
    "annul": {"P": "Omen of Sinistral Annulment", "S": "Omen of Dextral Annulment"},
    "cryst": {"P": "Omen of Sinistral Crystallisation", "S": "Omen of Dextral Crystallisation"},
    "necro": {"P": "Omen of Sinistral Necromancy", "S": "Omen of Dextral Necromancy"},
    # the next Chaos Orb removes only a prefix / suffix (the mod it adds is random)
    "erase": {"P": "Omen of Sinistral Erasure", "S": "Omen of Dextral Erasure"},
}
GREATER, ECHOES, LIGHT = "Omen of Greater Exaltation", "Omen of Abyssal Echoes", "Omen of Light"
LORD_OMEN = {"kurgal": "Omen of the Blackblooded", "ulaman": "Omen of the Sovereign", "amanamu": "Omen of the Liege"}
LORD_RU = {"kurgal": "Kurgal", "ulaman": "Ulaman", "amanamu": "Amanamu", "altered": "Otherworldly (Altered)"}
ANNUL, FRACTURE, ARTIFICER = "Orb of Annulment", "Fracturing Orb", "Artificer's Orb"
WHITTLING = "Omen of Whittling"
RUNE = {"kolr": "Kolr's Hunt", "serle": "Serle's Triumph", "astrid": "Astrid's Creativity"}
# mod tier weights set by hand (mod id -> weight): tiers poe2db does not publish, where the rank estimate (craft.weigher)
# is known to be off. +2 to Level of all Projectile Skills (Kolr's Hunt): 200
WEIGHT_OVERRIDE = {"MarksmanInfluenceProjectileSkills2": 200}
CORRUPT_ESS = {"Essence of Hysteria", "Essence of Delirium", "Essence of Horror", "Essence of Insanity",
               "Essence of the Abyss", "Essence of the Breach"}
# catalysts (jewellery quality) by the mod tag they scale, as PoB lists them
CATALYST = [("life", "Flesh Catalyst"), ("mana", "Neural Catalyst"), ("defences", "Carapace Catalyst"),
            ("armour", "Carapace Catalyst"), ("evasion", "Carapace Catalyst"), ("energyshield", "Carapace Catalyst"),
            ("physical", "Uul-Netol's Catalyst"), ("fire", "Xoph's Catalyst"), ("cold", "Tul's Catalyst"),
            ("lightning", "Esh's Catalyst"), ("chaos", "Chayula's Catalyst"), ("attack", "Reaver Catalyst"),
            ("caster", "Sibilant Catalyst"), ("speed", "Skittering Catalyst"), ("attribute", "Adaptive Catalyst"),
            ("minion", "Necrotic Catalyst")]
# Omen of Catalysing Exaltation: the next Exalted Orb consumes all catalyst quality to raise the chance of mods of that
# type. The weight formula is not published: x(1 + 0.2 * quality) for matching mods (CraftOfExile, unverified), at 20%
# At 40% (the maximum with Essence of the Breach, +20%) the omen gives only a mod of that type: fire quality on an amulet
# suffix -> fire resistance or all elemental resistances, ~50/50 by their weights (player's word)
CATALYSING = "Omen of Catalysing Exaltation"
CATALYSING_Q = 20
CATALYSING_QMAX = 40
BREACH_ESS = "Essence of the Breach"
# roles a player can give a wanted mod in the craft goal (empty = the planner decides)
ROLES = {"frac": "фрактур", "chaos": "Chaos-спам", "slam": "Exalted", "bone": "кость", "cata": "каталисты + омен",
         "ess": "эссенция"}
SIDE_RU = {"P": "префикс", "S": "суффикс"}


def forge_kind(cls):
    """which Forgemark materials an item class takes: "Weapon or Quiver", "Armour or Belt", "Amulet or Ring\""""
    return "armour" if cls in ARMOUR or cls == "Belt" else "jewellery" if cls in JEWELLERY else "weapon"


def bone_kind(cls):
    return "Collarbone" if cls in JEWELLERY else "Rib" if cls in ARMOUR else "Jawbone"


# ---------------------------------------------------------------- trade site and poe.ninja
PSEUDO = {  # trade-site pseudo stats a goal can use: total over these mod groups, or empty affixes
    "pseudo.pseudo_total_elemental_resistance": ("+#% total Elemental Resistance", ("FireResistance", "ColdResistance", "LightningResistance")),
    "pseudo.pseudo_total_resistance": ("+#% total Resistance", ("FireResistance", "ColdResistance", "LightningResistance", "ChaosResistance")),
    "pseudo.pseudo_total_fire_resistance": ("+#% total to Fire Resistance", ("FireResistance",)),
    "pseudo.pseudo_total_cold_resistance": ("+#% total to Cold Resistance", ("ColdResistance",)),
    "pseudo.pseudo_total_lightning_resistance": ("+#% total to Lightning Resistance", ("LightningResistance",)),
    "pseudo.pseudo_total_chaos_resistance": ("+#% total to Chaos Resistance", ("ChaosResistance",)),
    "pseudo.pseudo_number_of_empty_prefix_mods": ("# Empty Prefix Modifiers", ()),
    "pseudo.pseudo_number_of_empty_suffix_mods": ("# Empty Suffix Modifiers", ()),
}

TRADE_CAT = {"Gloves": "armour.gloves", "Boots": "armour.boots", "Helmet": "armour.helmet", "Body Armour": "armour.chest",
             "Shield": "armour.shield", "Buckler": "armour.buckler", "Focus": "armour.focus", "Quiver": "armour.quiver",
             "Ring": "accessory.ring", "Amulet": "accessory.amulet", "Belt": "accessory.belt",
             "Wand": "weapon.wand", "Staff": "weapon.staff", "Warstaff": "weapon.warstaff", "Sceptre": "weapon.sceptre",
             "Bow": "weapon.bow", "Crossbow": "weapon.crossbow", "Spear": "weapon.spear", "Flail": "weapon.flail",
             "Talisman": "weapon.talisman", "Dagger": "weapon.dagger", "Claw": "weapon.claw",
             "One Hand Sword": "weapon.onesword", "Two Hand Sword": "weapon.twosword", "One Hand Axe": "weapon.oneaxe",
             "Two Hand Axe": "weapon.twoaxe", "One Hand Mace": "weapon.onemace", "Two Hand Mace": "weapon.twomace",
             # 1.0 shield classes (still "Shields" in game): all shields until the trade site has categories of their own
             "Tower Shield": "armour.shield", "Crest Shield": "armour.shield", "Targe": "armour.shield",
             "Trap": "weapon.trap"}

# + bones, omens, alloys, catalysts, Forgemark materials (poe.ninja names its sections as the trade site's exchange does;
# an unknown section answers with an empty list)
NINJA_TYPES = ("Currency", "Essences", "Runes", "Abyss", "Ritual", "Verisium", "Breach") + (("Forgemarks",) if V1 else ())

META_RUNES = {"kolr": "Can roll Marksman modifiers", "serle": "+1 Suffix Modifier allowed",
              "astrid": "Can have 1 additional Crafted Modifier"}
