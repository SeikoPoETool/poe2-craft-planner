#!/usr/bin/env python3
"""Rebuild engine/poe2db.json — the crafting data of the current patch — from poe2db.tw (run after a PoE2 patch).

  python3 tools/update_poe2db.py                  # writes engine/poe2db.new.json and prints what changed
  python3 tools/update_poe2db.py --apply          # replaces engine/poe2db.json (the old one goes to poe2db.bak.json)
  python3 tools/update_poe2db.py --cache DIR      # keep the downloaded pages in DIR and reuse them

Why not Path of Building alone: its ModItem.lua comes days after a patch, has no spawn weights and no mod families.
The file holds, per item class page (armour per attribute type: Helmets_int, Gloves_str_dex...):
  mods   {id: [side, group, families, level, lines, tags, affix name]}
  pages  {page: {"normal": {id: weight}, "est": [ids whose weight is an estimate], "des": {lord: [ids]},
                 "runes": {"marksman"...: [ids]}, "ess": [[essence name, id, level, level of the natural tier it equals]],
                 "alloys": [[alloy name, id]]}}
engine/poe2db_bases.json: [{name, type, tags, weapon / armour, implicit, req}] — base types with the patch's numbers; the
worker adds the ones Path of Building does not know yet and corrects the numbers of the ones it knows.

Ids and groups: a mod whose text and side Path of Building has keeps its id and group there (saved craft links refer to
groups); a stat it does not have gets a group made of its family and text. Weights: "DropChance" of the page. The site
shows 1 for a mod whose weight is not published (every new mod of a patch): then the weight is taken from what is known,
in this order — the same mod or the same affix name and level before the patch, the same mod on another item class, the
old tiers of the same stat counted from the top; the rest is left to craft.weigher() (mean weight of the same rank).

A class whose table the site does not show (Tower and Crest Shields after 1.0, armour of all three attributes) is put
together from its sibling pages and Path of Building's list. Needs only the Python standard library; about one request per second.
"""
import argparse, collections, html, json, os, re, shutil, sys, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(HERE, "engine")
POB = os.path.join(ENGINE, "pob2", "src", "Data")
sys.path.insert(0, HERE)
from gamedata import ATTR, PAGE  # noqa: E402

UA = "Mozilla/5.0 (compatible; poe2-optimizer-local)"
BASE = "https://poe2db.tw/us/"
# pages split by attribute type, as craft.weight_page() looks them up
SPLIT = {"Gloves": "armour", "Helmets": "armour", "Body_Armours": "armour", "Boots": "armour", "Shields": "shield"}
SHIELD_ATTR = ("str", "str_dex", "str_int")
META = ("marksman", "decay", "chronomancy", "soul", "destruction", "berserking")  # mods a meta rune allows
LORDS = {"amanamu": "amanamu", "kurgal": "kurgal", "ulaman": "ulaman"}
# base pages -> Path of Building type; only classes with a stat block per base (armour values: PoB has them)
BASE_PAGES = {"One_Hand_Swords": "One Hand Sword", "Two_Hand_Swords": "Two Hand Sword", "Daggers": "Dagger", "Traps": "TrapTool",
              "One_Hand_Maces": "One Hand Mace", "Two_Hand_Maces": "Two Hand Mace", "Quarterstaves": "Staff", "Bows": "Bow",
              "Crossbows": "Crossbow", "Spears": "Spear", "Wands": "Wand", "Staves": "Staff", "Foci": "Focus",
              "Sceptres": "Sceptre", "Talismans": "Talisman", "Flails": "Flail", "Claws": "Claw", "Belts": "Belt", "Amulets": "Amulet"}
WEAPON_NUMBERS = {"One Hand Sword", "Two Hand Sword", "Dagger", "TrapTool", "One Hand Mace", "Two Hand Mace", "Staff", "Bow",
                  "Crossbow", "Spear", "Talisman", "Flail", "Claw"}

CACHE = None


def fetch(page):
    fn = os.path.join(CACHE, page.replace("/", "_").replace("'", "") + ".html") if CACHE else None
    if fn and os.path.exists(fn):
        return open(fn, encoding="utf-8", errors="replace").read()
    for _ in range(3):
        try:
            req = urllib.request.Request(BASE + page, headers={"User-Agent": UA})
            t = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
            if fn:
                open(fn, "w", encoding="utf-8").write(t)
            time.sleep(1)
            return t
        except urllib.error.HTTPError as ex:
            if ex.code == 404:
                return None
            time.sleep(5)
        except Exception as ex:  # noqa: BLE001
            print(f"  {page}: {ex} (retry)", file=sys.stderr)
            time.sleep(5)
    return None


def mods_view(text):
    i = text.find("ModsView({") if text else -1
    return json.JSONDecoder().raw_decode(text[i + len("ModsView("):])[0] if i >= 0 else None


# ---------------------------------------------------------------- text
NUM = re.compile(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)|\d+(?:\.\d+)?")


def strip(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or "")).replace("—", "-").replace("–", "-")).strip()


def text_lines(s):
    return [x for x in (strip(l) for l in re.split(r"<br\s*/?>", s or "")) if x]


def key(lines):
    return tuple(sorted(l.lower() for l in lines))


def tmpl(lines):
    return " / ".join(sorted(NUM.sub("#", l).lower() for l in lines))


# ---------------------------------------------------------------- Path of Building
MOD_RX = re.compile(r'\["(\w+)"\] = \{ (?:type = "(Prefix|Suffix|Corrupted)", )?affix = "([^"]*)", (.*?)statOrder = \{[^}]*\}, '
                    r'level = (\d+), group = "(\w+)", weightKey = \{([^}]*)\}, weightVal = \{([^}]*)\},(?: tags = \{[^}]*\},)? '
                    r'modTags = \{([^}]*)\}')


def pob_mods(*files):
    out = {}
    for fn in files:
        p = os.path.join(POB, fn)
        if not os.path.exists(p):
            continue
        for m in MOD_RX.finditer(open(p, encoding="utf-8").read()):
            out[m.group(1)] = {"id": m.group(1), "side": {"Prefix": "P", "Suffix": "S"}.get(m.group(2)), "name": m.group(3),
                               "lines": [x.replace('\\"', '"') for x in re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(4))],
                               "level": int(m.group(5)), "group": m.group(6), "keys": re.findall(r'"([^"]+)"', m.group(7)),
                               "vals": [float(x) for x in re.findall(r"[\d.]+", m.group(8))],
                               "tags": re.findall(r'"([^"]+)"', m.group(9))}
    return out


def rolls(m, tags):
    """can this Path of Building mod roll on a base with these tags (the first matching tag decides)"""
    for k, v in zip(m["keys"], m["vals"]):
        if k in tags:
            return v > 0
    return False


def pob_bases():
    """{type: [(name, tags, text of the entry)]}"""
    out = collections.defaultdict(list)
    d = os.path.join(POB, "Bases")
    for fn in sorted(os.listdir(d)):
        for m in re.finditer(r'itemBases\["([^"]+)"\] = \{\n(.*?)\n\}', open(os.path.join(d, fn), encoding="utf-8").read(), re.S):
            b = m.group(2)
            name = re.search(r'\tname = "([^"]+)"', b)
            t = re.search(r'\ttype = "([^"]+)"', b)
            tags = set(re.findall(r"(\w+) = true", (re.search(r"tags = \{([^}]*)\}", b) or [0, ""])[1]))
            if t and "hidden = true" not in b:
                sub = re.search(r'subType = "([^"]+)"', b)
                cls = "Warstaff" if sub and sub.group(1) == "Warstaff" else "Buckler" if "buckler" in tags or (
                    t.group(1) == "Shield" and "dex_shield" in tags) else "Trap" if t.group(1) == "TrapTool" else t.group(1)
                out[cls].append((name.group(1) if name else m.group(1), tags, b))
    return out


# ---------------------------------------------------------------- build
class Build:
    def __init__(self):
        self.item = pob_mods("ModItem.lua")
        self.excl = pob_mods("ModItemExclusive.lua")
        self.veiled = pob_mods("ModVeiled.lua")
        self.all = dict(self.excl, **dict(self.veiled, **self.item))
        self.exact, self.tm = collections.defaultdict(list), collections.defaultdict(list)
        for m in self.all.values():
            self.exact[key(m["lines"])].append(m)
            self.tm[tmpl(m["lines"])].append(m)
        self.bases = pob_bases()
        self.old_w = json.load(open(os.path.join(ENGINE, "mod_weights.json"), encoding="utf-8"))
        self.ess_ids = set(re.findall(r'= "(\w+)"', open(os.path.join(POB, "Essence.lua"), encoding="utf-8").read()))
        self.mods, self.seen = {}, {}
        self.new_stats = collections.defaultdict(set)

    def tags_of(self, page):
        cls = next((c for c, p in PAGE.items() if p == page or page.startswith(p + "_") and p in SPLIT), None)
        attr = page[len(PAGE[cls]) + 1:] if cls and PAGE[cls] in SPLIT else None
        best = None
        for _, tags, _ in self.bases.get(cls, []):
            if attr is None:
                best = tags if best is None else best & tags  # what every base of the class has
            elif f"{attr}_{SPLIT[PAGE[cls]]}" in tags:
                return tags
        if best is None and page.startswith("Body_Armours"):
            best = {"armour", "body_armour", attr + "_armour", "default"}
        return best or set()

    def page_groups(self, rows, tags):
        """{(side, stat): group} of a page: one Path of Building group per stat and side. The same text may stand in several
        of its groups (accuracy on gloves and on weapons): the one most tiers of this page match wins"""
        cand = collections.defaultdict(collections.Counter)
        for side, lines, level, fam in rows:
            t = (side, tmpl(lines))
            for m in self.tm.get(t[1], []):
                if m["id"] in self.ess_ids or m["id"] in self.veiled:
                    continue
                r = rolls(m, tags)
                cand[t][m["group"]] += (1 if r else 0.05) * (1 if m["side"] == side else 0.0001) * \
                    (100 if key(m["lines"]) == key(lines) else 1)
        return {t: c.most_common(1)[0][0] for t, c in cand.items()}

    def put(self, side, lines, level, fam, tags, name, page_tags, kind="normal", page_groups=None):
        """id of the mod in self.mods (made on first sight)"""
        forced = (page_groups or {}).get((side, tmpl(lines)))
        k = (side, key(lines), level, tuple(fam), forced)
        if k in self.seen:
            return self.seen[k]
        pref = lambda m: (m["side"] == side, (m["id"] in self.ess_ids) == (kind == "essence"), rolls(m, page_tags),
                          m["id"] in self.item, m["level"] == level)
        same = sorted((m for m in self.exact.get(key(lines), []) if m["side"] == side and forced in (None, m["group"])),
                      key=pref, reverse=True)
        near = sorted(self.tm.get(tmpl(lines), []), key=pref, reverse=True)
        if kind == "desecrated":
            near = sorted(near, key=lambda m: m["id"] in self.veiled, reverse=True)
        pob = same[0] if same else None
        group = forced or (pob or (near[0] if near else {})).get("group")
        if not group and fam:  # the same stat reworded: Path of Building often names the group after the family
            src = self.veiled if kind == "desecrated" else self.item
            if any(m["group"] == fam[0] and rolls(m, page_tags) for m in src.values()) and \
                    fam[0] not in (page_groups or {}).values():
                group = fam[0]
        if not group:
            self.new_stats[tmpl(lines)].add(side)
            slug = re.sub(r"[^a-z]+", " ", tmpl(lines)).split()
            group = "N" + "".join(f[:40] for f in fam[:1]) + "".join(w[:5].capitalize() for w in slug[:7])
        mid = pob["id"] if pob and pob["id"] not in self.mods else f"{group}@{side}{level}"
        while mid in self.mods:
            mid += "~"
        # the tags of Path of Building also name the desecration lord and what a catalyst scales
        self.mods[mid] = [side, group, list(fam), level, lines, (pob["tags"] if pob else [t for t in tags]) or tags, name]
        self.seen[k] = mid
        return mid

    def weight(self, page, mid, m, name, level, dc, old_names, on_page):
        """(weight or None, estimated?)"""
        if dc > 1:
            return dc, False
        old = self.old_w.get(page) or {}
        if old.get(mid):
            return old[mid], True
        c = old_names.get((m[0], name, level))
        if c:
            return c, True
        return None, True

    def page(self, page, obj):
        tags = self.tags_of(page)
        normal, est, old_names, raw = {}, [], {}, []
        old = self.old_w.get(page) or {}
        cnt = collections.defaultdict(collections.Counter)
        for i, w in old.items():
            o = self.all.get(i)
            if o:
                cnt[(o["side"], o["name"], o["level"])][w] += 1
        old_names = {k: c.most_common(1)[0][0] for k, c in cnt.items()}
        rows = []
        for m in obj.get("normal") or []:
            try:
                dc = int(m.get("DropChance") or 0)
            except ValueError:
                dc = 0
            sp = [x for x in m.get("spawn_no") or [] if x != "default" and not x.startswith("no_")]
            if dc <= 1 and sp and tags and not tags & set(sp):
                continue  # listed on every page without a weight, rolls only on the classes named there
            side = "P" if m["ModGenerationTypeID"] == "1" else "S"
            lines = text_lines(m["str"])
            if not lines:
                continue
            raw.append((side, lines, int(m["Level"]), m.get("ModFamilyList") or [],
                        re.findall(r'data-tag="([^"]+)"', "".join(m.get("mod_no") or [])), m.get("Name") or "", dc))
        groups = self.page_groups([r[:4] for r in raw], tags)
        for side, lines, level, fam, badges, name, dc in raw:
            mid = self.put(side, lines, level, fam, badges, name, tags, "normal", groups)
            groups.setdefault((side, tmpl(lines)), self.mods[mid][1])
            rows.append((mid, name, level, dc))
        for mid, name, level, dc in rows:
            w, e = self.weight(page, mid, self.mods[mid], name, level, dc, old_names, rows)
            normal[mid] = w
            if e:
                est.append(mid)
        des = collections.defaultdict(list)
        for m in obj.get("desecrated") or []:
            lord = next((v for k, v in LORDS.items() if k in (m.get("Name") or "").lower()), None)
            lines = text_lines(m["str"])
            if lord and lines:
                des[lord].append(self.put("P" if m["ModGenerationTypeID"] == "1" else "S", lines, int(m["Level"]),
                                          m.get("ModFamilyList") or [], re.findall(r'data-tag="([^"]+)"', "".join(m.get("mod_no") or [])),
                                          m["Name"], tags, "desecrated", groups))
        if page in ("Rings", "Amulets", "Belts"):
            for m in obj.get("breach_otherworldly") or []:
                lines = text_lines(m["str"])
                des["altered"].append(self.put("P" if m["ModGenerationTypeID"] == "1" else "S", lines, int(m["Level"]),
                                               m.get("ModFamilyList") or [], re.findall(r'data-tag="([^"]+)"', "".join(m.get("mod_no") or [])),
                                               m.get("Name") or "", tags, "desecrated", groups))
        runes = {}
        for r in META:
            ids = [self.put("P" if m["ModGenerationTypeID"] == "1" else "S", text_lines(m["str"]), int(m["Level"]),
                            m.get("ModFamilyList") or [], re.findall(r'data-tag="([^"]+)"', "".join(m.get("mod_no") or [])),
                            m.get("Name") or "", tags | {r}, "normal", groups)
                   for m in obj.get(r) or [] if text_lines(m["str"])]
            if ids:
                runes[r] = ids
        # the crafted mods an essence / Alloy puts on this class. The third value: the level of the best natural tier of the
        # same stat it reaches (a Perfect essence's "+2 to Level of all Spell Skills" of level 72 is not a +3 of level 60)
        ess, al, done = [], [], set()
        tiers = collections.defaultdict(list)
        for side, lines, level, *_ in raw:
            tiers[(side, tmpl(lines))].append((level, self.low(lines)))
        for sec in ("essence", "perfect_essence"):
            for m in obj.get(sec) or []:
                name, lines = strip(m.get("Name")), text_lines(m["str"])
                if not lines or lines[0].startswith("Mark of the Abyssal Lord") or (name, key(lines)) in done:
                    continue
                done.add((name, key(lines)))
                side, lv = "P" if m["ModGenerationTypeID"] == "1" else "S", int(m["Level"])
                mid = self.put(side, lines, lv, m.get("ModFamilyList") or [],
                               re.findall(r'data-tag="([^"]+)"', "".join(m.get("mod_no") or [])), "", tags, "essence", groups)
                if name.endswith(" Alloy"):
                    al.append([name, mid])
                    continue
                low = self.low(lines)
                eq = max([l for l, v in tiers.get((side, tmpl(lines)), []) if all(a >= b for a, b in zip(low, v))] or [1]) \
                    if (side, tmpl(lines)) in tiers else lv
                ess.append([name, mid, lv, eq])
        return {"normal": normal, "est": est, "des": dict(des), "runes": runes, "ess": ess, "alloys": al}

    @staticmethod
    def low(lines):
        """the lowest roll of every number, lines in a fixed order"""
        return [float(a or (c if c else 0)) for l in sorted(lines, key=lambda x: NUM.sub("#", x).lower())
                for a, c in ((m.group(1), None if m.group(1) else m.group(0)) for m in NUM.finditer(l))]

    def fill_weights(self, pages):
        """the rest of the unpublished weights: the same mod on other classes, then the old tiers of the same stat"""
        pub = collections.defaultdict(collections.Counter)
        for p in pages.values():
            for i, w in p["normal"].items():
                if w:
                    pub[i][w] += 1
        for page in self.old_w:  # classes whose weights were published before the patch
            for i, w in self.old_w[page].items():
                pub[i][w] += 0
        left = 0
        for page, p in pages.items():
            fam = collections.defaultdict(list)
            for i, w in p["normal"].items():
                m = self.mods[i]
                fam[(m[0], tmpl(m[4]))].append(i)
            old = collections.defaultdict(list)
            for i, w in (self.old_w.get(page) or {}).items():
                o = self.all.get(i)
                if o:
                    old[tmpl(o["lines"])].append((o["level"], w))
            for (s, t), ids in fam.items():
                ids.sort(key=lambda i: -self.mods[i][3])
                o = sorted(old.get(t, []), reverse=True)
                for r, i in enumerate(ids):
                    if p["normal"][i]:
                        continue
                    if pub.get(i):
                        p["normal"][i] = max(pub[i].items(), key=lambda x: (x[1], x[0]))[0]
                    elif o:
                        p["normal"][i] = o[min(r, len(o) - 1)][1]
                # tiers still open: the nearest tier of the stat with a weight
                for i in ids:
                    if not p["normal"][i]:
                        k = [(abs(self.mods[j][3] - self.mods[i][3]), p["normal"][j]) for j in ids if p["normal"][j]]
                        if k:
                            p["normal"][i] = min(k)[1]
            # a new stat of a known family (+3 to Trap Skills next to +3 to Spell Skills): the same level there
            by = collections.defaultdict(list)
            for i, w in p["normal"].items():
                if w:
                    for f in self.mods[i][2]:
                        by[(self.mods[i][0], f)].append((self.mods[i][3], w))
            for i, w in list(p["normal"].items()):
                if not w:
                    k = [x for f in self.mods[i][2] for x in by.get((self.mods[i][0], f), [])]
                    if k:
                        p["normal"][i] = min(k, key=lambda x: (abs(x[0] - self.mods[i][3]), x[1]))[1]
                    else:
                        left += 1
        return left

    def like_page(self, page, sibs, pages):
        """a class the site has no table for (Tower and Crest Shields; gloves, boots and helmets of all three attributes):
        every Path of Building mod such a base rolls, with the patch's tiers where a sibling page has the same stat"""
        tags = self.tags_of(page)
        src = {"normal": {}, "ess": [], "alloys": []}
        have = collections.defaultdict(list)
        for sib in sibs:
            for i, w in pages[sib]["normal"].items():
                m = self.mods[i]
                if i not in src["normal"] and not any(self.mods[j][3:5] == m[3:5] for j in have[(m[0], m[1])]):
                    have[(m[0], m[1])].append(i)
                    src["normal"][i] = w
            for k in ("ess", "alloys"):
                src[k] += [e for e in pages[sib][k] if e not in src[k]]
        normal, est, done = {}, [], set()
        for i, m in self.item.items():
            if not m["side"] or not rolls(m, tags):
                continue
            g = (m["side"], m["group"])
            if g in have:
                if g not in done:
                    done.add(g)
                    for j in have[g]:
                        normal[j] = src["normal"][j]
                        est.append(j)
                continue
            j = self.put(m["side"], m["lines"], m["level"], [m["group"]], m["tags"], m["name"], tags)
            normal[j] = (self.old_w.get(page) or {}).get(i)
            est.append(j)
        des = collections.defaultdict(list)
        for i, m in self.veiled.items():
            lord = next((t[:-4] for t in m["tags"] if t.endswith("_mod") and t[:-4] in LORDS), None)
            if lord and m["side"] and rolls(m, tags):
                des[lord].append(self.put(m["side"], m["lines"], m["level"], [m["group"]], m["tags"], m["name"], tags, "desecrated"))
        groups, other = {self.mods[i][1] for i in normal}, {self.mods[i][1] for i in src["normal"]}
        # an essence of a stat the sibling rolls and this base does not (Evasion on a Tower Shield) is not for it
        ess = [e for e in src["ess"] if self.mods[e[1]][1] in groups or self.mods[e[1]][1] not in other]
        return {"normal": normal, "est": est, "des": dict(des), "runes": {}, "ess": ess, "alloys": src["alloys"]}

    def base_list(self):
        out = []
        for page, typ in BASE_PAGES.items():
            text = fetch(page)
            if not text:
                continue
            known = {n: t for n, t, _ in self.bases.get("Warstaff" if page == "Quarterstaves" else "Trap" if typ == "TrapTool" else typ, [])}
            common = set.intersection(*[set(t) for t in known.values()]) if known else {"default"}
            seen = set()
            text = text[:text.find("new ModsView(")] if "new ModsView(" in text else text
            for b in text.split('<div class="d-flex border-top rounded">')[1:]:
                m = re.search(r'<div class="flex-grow-1 ms-2"><a class="whiteitem ([^"]*)"[^>]*>([^<]+)</a>(.*)', b, re.S)
                if not m:
                    continue
                name = strip(m.group(2))
                if name in seen or name.startswith(("Runeforged", "Runemastered", "[DNT", "Energy Blade")):
                    continue
                rows = [strip(x) for x in re.split(r"</?(?:div|br|li|ul)[^>]*>", m.group(3))]
                e = {"name": name, "type": typ, "new": name not in known}
                if page == "Quarterstaves":
                    e["sub"] = "Warstaff"
                wp, impl = {}, []
                ok = False
                for l in (x for x in rows if x):
                    r = re.match(r"(Physical|Fire|Cold|Lightning|Chaos) Damage: ([\d.]+)-([\d.]+)$", l)
                    if r:
                        wp[r.group(1) + "Min"], wp[r.group(1) + "Max"] = float(r.group(2)), float(r.group(3)); ok = True
                    elif l.startswith("Critical Hit Chance: "):
                        wp["CritChanceBase"] = float(re.search(r"[\d.]+", l).group()); ok = True
                    elif l.startswith("Attacks per Second: "):
                        wp["AttackRateBase"] = float(re.search(r"[\d.]+", l).group()); ok = True
                    elif l.startswith("Reload Time: "):
                        wp["ReloadTimeBase"] = float(re.search(r"[\d.]+", l).group())
                    elif l.startswith("Requires: "):
                        q = {"level": int((re.search(r"Level (\d+)", l) or [0, 0])[1])}
                        for n, a in re.findall(r"(\d+) (Str|Dex|Int)", l):
                            q[a.lower()] = int(n)
                        e["req"] = {k: v for k, v in q.items() if v}
                    elif l.startswith("Energy Shield: "):
                        e["armour"] = {"EnergyShield": int(re.search(r"\d+", l).group())}; ok = True
                    elif re.match(r"(Weapon Range|Throw Time|Detonation Type|Spirit|Armour|Evasion|Block chance|Base Movement Speed|Charm Slots)\b.*:", l):
                        ok = True
                    elif l.startswith("local "):
                        continue
                    elif re.search(r"[a-z]", l) and len(l) < 160:
                        impl.append(l)
                if not ok and not impl:
                    continue
                seen.add(name)
                if typ in WEAPON_NUMBERS and wp.get("AttackRateBase"):
                    e["weapon"] = wp
                e["implicit"] = impl
                if e["new"]:
                    e["tags"] = sorted(common)
                elif not e.get("weapon"):
                    continue  # nothing to correct
                out.append(e)
        return out

    def run(self):
        pages = {}
        for cls, p in PAGE.items():
            if p in ("Tower_Shields", "Crest_Shields", "Targes"):
                continue
            for a in (SHIELD_ATTR if p == "Shields" else ATTR) if p in SPLIT else (None,):
                page = f"{p}_{a}" if a else p
                text = fetch(page)
                if text is None and p == "Shields" and a == "str_dex":
                    text = fetch("Targes")
                obj = mods_view(text)
                if not obj:
                    if not (p in SPLIT and a == "str_dex_int"):  # few classes have bases of all three attributes
                        print(f"  {page}: no table on poe2db")
                    continue
                pages[page] = self.page(page, obj)
        for page, sibs in [(f"Shields_{a}", ("Shields_str_dex",)) for a in ("str", "str_int")] + \
                [(f"{p}_str_dex_int", tuple(f"{p}_{a}" for a in ("str_dex", "str_int", "dex_int"))) for p in ("Gloves", "Boots", "Helmets")]:
            if page not in pages and all(s in pages for s in sibs):
                pages[page] = self.like_page(page, sibs, pages)
                print(f"  {page}: from {', '.join(sibs)} and Path of Building")
        left = self.fill_weights(pages)
        n = sum(len(p["normal"]) for p in pages.values())
        e = sum(len(p["est"]) for p in pages.values())
        print(f"pages {len(pages)}, mods {n}, weights estimated {e} (of them {left} by tier rank only), new stats {len(self.new_stats)}")
        bases = self.base_list()
        print(f"bases {len(bases)}, new {sum(b['new'] for b in bases)}")
        used = {i for p in pages.values() for i in p["normal"]} | {i for p in pages.values() for x in p["des"].values() for i in x} | \
            {i for p in pages.values() for x in p["runes"].values() for i in x} | \
            {e[1] for p in pages.values() for e in p["ess"] + p["alloys"]}
        return {"version": "1.0.0", "date": time.strftime("%Y-%m-%d"), "mods": {i: m for i, m in self.mods.items() if i in used},
                "pages": pages}, bases


def diff(old, new):
    for pg in sorted(set(old.get("pages", {})) | set(new["pages"])):
        a, b = old.get("pages", {}).get(pg, {}).get("normal", {}), new["pages"].get(pg, {}).get("normal", {})
        add, gone = set(b) - set(a), set(a) - set(b)
        ch = [i for i in set(a) & set(b) if a[i] != b[i]]
        if add or gone or ch:
            print(f"  {pg}: +{len(add)} -{len(gone)} weights changed {len(ch)}")


def main():
    global CACHE
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="replace engine/poe2db.json (the old one -> poe2db.bak.json)")
    ap.add_argument("--cache", help="folder for the downloaded pages")
    a = ap.parse_args()
    if a.cache:
        CACHE = a.cache
        os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(ENGINE, "poe2db.json")
    old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    new, bases = Build().run()
    if not new["pages"]:
        sys.exit("poe2db did not answer: nothing written")
    diff(old, new)
    out = path if a.apply else path.replace(".json", ".new.json")
    if a.apply and os.path.exists(path):
        shutil.copy(path, path.replace(".json", ".bak.json"))
    json.dump(new, open(out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(bases, open(os.path.join(ENGINE, "poe2db_bases.json" if a.apply else "poe2db_bases.new.json"), "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    print(f"written {out} ({os.path.getsize(out) // 1024} KB)" + ("" if a.apply else " — run with --apply to replace"))


if __name__ == "__main__":
    main()
