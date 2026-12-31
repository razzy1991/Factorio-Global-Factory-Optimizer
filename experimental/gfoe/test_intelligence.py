"""Blueprint intelligence on synthetic records. Nothing here comes from a real blueprint library."""
import copy
import json
import unittest
from fractions import Fraction as F

from .intelligence import SCHEMA, analyze, from_importer
from .intelligence.prototypes import Prototypes
from .production_layouts import CIRCUIT, PRODUCTS, layout

N, E, S, W = 0, 4, 8, 12


def item(name, amount=1, **extra):
    return dict(type="item", name=name, amount=amount, **extra)


def fluid(name, amount):
    return dict(type="fluid", name=name, amount=amount)


def recipe(energy, ingredients, products, categories=("crafting",), productivity=True, **extra):
    return dict(energy=energy, ingredients=ingredients, products=products, categories=list(categories),
                allowed_effects=dict(speed=True, productivity=productivity), maximum_productivity=3, **extra)


def machine(kind, speed, categories, slots, **base):
    return dict(type=kind, crafting_speed=speed, crafting_categories=list(categories), module_slots=slots,
                allowed_effects=dict(speed=True, productivity=True, consumption=True),
                effect_receiver=dict(base_effect=base))


# A hand-written subset in the gfoe-game-data/1 shape. Module values are stock 2.1.23.
GAME = dict(
    game_version="2.1.23",
    recipes={
        "iron-plate": recipe(3.2, [item("iron-ore")], [item("iron-plate")], ["smelting"]),
        "copper-plate": recipe(3.2, [item("copper-ore")], [item("copper-plate")], ["smelting"]),
        "iron-gear-wheel": recipe(.5, [item("iron-plate", 2)], [item("iron-gear-wheel")]),
        "copper-cable": recipe(.5, [item("copper-plate")], [item("copper-cable", 2)]),
        "electronic-circuit": recipe(.5, [item("iron-plate"), item("copper-cable", 3)], [item("electronic-circuit")]),
        "automation-science-pack": recipe(5, [item("copper-plate"), item("iron-gear-wheel")],
                                          [item("automation-science-pack")]),
        "transport-belt": recipe(.5, [item("iron-plate"), item("iron-gear-wheel")], [item("transport-belt", 2)],
                                 productivity=False),
        "inserter": recipe(.5, [item("electronic-circuit"), item("iron-gear-wheel"), item("iron-plate")],
                           [item("inserter")], productivity=False),
        "pipe": recipe(.5, [item("iron-plate")], [item("pipe")], productivity=False),
        "iron-chest": recipe(.5, [item("iron-plate", 8)], [item("iron-chest")], productivity=False),
        "stone-furnace": recipe(.5, [item("stone", 5)], [item("stone-furnace")], productivity=False),
        "plastic-bar": recipe(1, [item("coal"), fluid("petroleum-gas", 20)], [item("plastic-bar", 2)], ["chemistry"]),
        "uranium-processing": recipe(12, [item("uranium-ore", 10)], [
            item("uranium-235", independent_probability=.007), item("uranium-238", independent_probability=.993)],
            ["centrifuging"]),
        "kovarex": recipe(60, [item("uranium-235", 40)], [item("uranium-235", 41, ignored_by_productivity=40)],
                          ["centrifuging"]),
    },
    entities={
        "assembling-machine-2": machine("assembling-machine", .75, ["crafting", "crafting-with-fluid"], 2),
        "assembling-machine-3": machine("assembling-machine", 1.25, ["crafting", "crafting-with-fluid"], 4),
        "chemical-plant": machine("assembling-machine", 1, ["chemistry"], 3),
        "centrifuge": machine("assembling-machine", 1, ["centrifuging"], 2),
        "foundry": machine("assembling-machine", 4, ["crafting"], 4, productivity=.5),
        "stone-furnace": machine("furnace", 1, ["smelting"], 0),
        "electric-furnace": machine("furnace", 2, ["smelting"], 2),
        "transport-belt": dict(type="transport-belt", belt_speed=.03125),
        "fast-transport-belt": dict(type="transport-belt", belt_speed=.0625),
    },
    items={
        "speed-module": dict(type="module", module_effects=dict(speed=.2, consumption=.5)),
        "speed-module-2": dict(type="module", module_effects=dict(speed=.3, consumption=.6)),
        "speed-module-3": dict(type="module", module_effects=dict(speed=.5, consumption=.7)),
        "productivity-module": dict(type="module", module_effects=dict(productivity=.04, speed=-.05)),
        "productivity-module-2": dict(type="module", module_effects=dict(productivity=.06, speed=-.1)),
        "productivity-module-3": dict(type="module", module_effects=dict(productivity=.1, speed=-.15)),
        "quality-module": dict(type="module", module_effects=dict(quality=.01, speed=-.05)),
        "efficiency-module": dict(type="module", module_effects=dict(consumption=-.3)),
        "iron-chest": dict(type="item", place_result="iron-chest"),
    },
    technologies={"electronics": dict(prerequisites=[], unlocks=["electronic-circuit"])},
)
STOCK = Prototypes.from_snapshot(GAME, "synthetic")


def modules(**counts):
    return [dict(id=dict(name=name.replace("_", "-")), items=dict(in_inventory=[dict(inventory=4, stack=i)
            for i in range(count)])) for name, count in counts.items()]


class Sheet:
    """A tiny blueprint drawing board. Tiles are named by their top left corner."""

    def __init__(self, label="", path=()):
        self.label, self.path, self.entities = label, path, []

    def add(self, name, x, y, direction=0, size=1, **fields):
        w, h = size if isinstance(size, tuple) else (size, size)
        self.entities.append(dict(entity_number=len(self.entities) + 1, name=name, direction=direction,
                                  position=dict(x=x + w / 2, y=y + h / 2), **fields))
        return self

    def belt(self, x, y, direction, length, name="transport-belt"):
        dx, dy = {N: (0, -1), E: (1, 0), S: (0, 1), W: (-1, 0)}[direction]
        for i in range(length):
            self.add(name, x + i * dx, y + i * dy, direction)
        return self

    def cell(self, x, product, name="assembling-machine-2", y=0, **fields):
        """Belt in on the north, machine, belt out on the south. Inserters face their pickup."""
        return (self.add("inserter", x + 1, y + 1, N).add(name, x, y + 2, size=3, recipe=product, **fields)
                .add("inserter", x + 1, y + 5, N))

    def record(self, **extra):
        return dict(id="bp-1", label=self.label, path=list(self.path), entities=self.entities, **extra)

    def analyze(self, game=STOCK, **extra):
        return analyze(self.record(), game, **extra)


def gears():
    return Sheet().belt(0, 0, E, 3).cell(0, "iron-gear-wheel").belt(0, 6, E, 3)


def from_layout(product, orientation=0):
    entities = [dict({k: v for k, v in e.items() if k not in "xy"}, entity_number=i + 1,
                     position=dict(x=e["x"], y=e["y"]))
                for i, e in enumerate(layout(product, orientation)["entities"])]
    return dict(id=product, label="", path=[], entities=entities)


def strong(result, medium="belt"):
    return [p for p in result["interfaces"]["candidates"] if p["medium"] == medium and p["confidence"] == "high"]


def names(result):
    return [c["category"] for c in result["classification"]]


def codes(result, key="diagnostics"):
    return {d["code"] for d in result[key]}


def findings(result):
    return {f["code"] for f in result["logistics"]["findings"]}


class ProductionTests(unittest.TestCase):
    def test_single_recipe(self):
        p = gears().analyze()["production"]
        self.assertEqual(p["theoretical"]["gross_production"], {"iron-gear-wheel": "90"})
        self.assertEqual(p["theoretical"]["gross_consumption"], {"iron-plate": "180"})
        row, = p["machines"]
        self.assertEqual((row["machine"], row["count"], row["recipe"], row["speed"], row["productivity"]),
                         ("assembling-machine-2", 1, "iron-gear-wheel", "3/4", "0"))

    def test_intermediates_are_a_balance_and_not_a_delivery_claim(self):
        s = Sheet().cell(0, "copper-cable").cell(4, "copper-cable").cell(8, "electronic-circuit")
        p = s.analyze()["production"]
        self.assertEqual(p["net"], {"produced": {"copper-cable": "90", "electronic-circuit": "90"},
                                    "consumed": {"copper-plate": "180", "iron-plate": "90"}})
        self.assertEqual(p["internal"], {"copper-cable": {"made": "360", "used": "270", "covered": True}})
        self.assertIsNone(p["verified_achievable"]["rates"])

    def test_effects_match_the_game(self):
        # crafting_speed and productivity_bonus read from Factorio 2.1.23 with powered beacons.
        cases = [
            ({}, {}, 0, "5/4", "0"),
            (dict(productivity_module_3=4), {}, 0, "1/2", "2/5"),
            (dict(productivity_module=4), dict(speed_module=2), 1, "7/4", "4/25"),
            (dict(productivity_module_3=4), dict(speed_module_3=2), 3, str(F("3.747375")), "2/5"),
            (dict(speed_module=3), dict(speed_module=2), 3, str(F("3.298875")), "0"),
            (dict(speed_module=1), dict(speed_module_2=1), 2, str(F("2.2955")), "0"),
            (dict(efficiency_module=4), dict(speed_module_2=1), 4, str(F("2.375")), "0"),
        ]
        spots = [(0, 4), (3, 4), (-3, 4), (-4, 0)]
        for own, theirs, beacons, speed, productivity in cases:
            with self.subTest(own=own, theirs=theirs, beacons=beacons):
                s = Sheet().add("assembling-machine-3", 10, 10, size=3, recipe=CIRCUIT, items=modules(**own))
                for dx, dy in spots[:beacons]:
                    s.add("beacon", 10 + dx, 10 + dy, size=3, items=modules(**theirs))
                row, = s.analyze()["production"]["machines"]
                self.assertEqual((row["speed"], row["productivity"], row["beacons"]), (speed, productivity, beacons))

    def test_productivity_raises_output_only(self):
        s = Sheet().add("assembling-machine-3", 0, 0, size=3, recipe=CIRCUIT, items=modules(productivity_module_3=4))
        t = s.analyze()["production"]["theoretical"]
        self.assertEqual(t["gross_production"], {CIRCUIT: "84"})        # 60 crafts x 1.4
        self.assertEqual(t["gross_consumption"], {"copper-cable": "180", "iron-plate": "60"})

    def test_out_of_range_beacon_and_older_module_format(self):
        s = Sheet().add("assembling-machine-3", 0, 0, size=3, recipe=CIRCUIT, items={"speed-module": 2})
        s.add("beacon", 7, 0, size=3, items=modules(speed_module=2))
        row, = s.analyze()["production"]["machines"]
        self.assertEqual((row["speed"], row["beacons"]), ("7/4", 0))

    def test_base_productivity_and_recipe_that_refuses_it(self):
        rows = (Sheet().add("foundry", 0, 0, size=5, recipe="copper-cable")
                .add("foundry", 9, 0, size=5, recipe="pipe").analyze()["production"]["machines"])
        self.assertEqual({r["recipe"]: r["productivity"] for r in rows}, {"copper-cable": "1/2", "pipe": "0"})

    def test_several_products_chances_and_protected_yield(self):
        t = (Sheet().add("centrifuge", 0, 0, size=3, recipe="uranium-processing").analyze()
             ["production"]["theoretical"]["gross_production"])
        self.assertEqual(t, {"uranium-235": str(F("0.035")), "uranium-238": str(F("4.965"))})
        t = (Sheet().add("centrifuge", 0, 0, size=3, recipe="kovarex", items=modules(productivity_module_3=2))
             .analyze()["production"]["theoretical"]["gross_production"])
        self.assertEqual(t, {"uranium-235": str(F(7, 10) * F("41.2"))})     # only the 41st gains

    def test_quality_modules_keep_the_total_and_warn(self):
        r = Sheet().add("assembling-machine-2", 0, 0, size=3, recipe="pipe", items=modules(quality_module=2)).analyze()
        self.assertEqual(r["production"]["theoretical"]["gross_production"], {"pipe": "81"})
        self.assertIn("quality-mix", codes(r))

    def test_missing_data_is_reported_and_left_out(self):
        s = (Sheet().add("assembling-machine-2", 0, 0, size=3, recipe="mystery")
             .add("assembling-machine-2", 4, 0, size=3)
             .add("assembling-machine-2", 8, 0, size=3, recipe="parameter-0")
             .add("assembling-machine-2", 12, 0, size=3, recipe="pipe", quality="rare")
             .add("chemical-plant", 16, 0, size=3, recipe="pipe")
             .add("assembling-machine-2", 20, 0, size=3, recipe="pipe", items=modules(odd_module=1))
             .add("modded-machine", 24, 0, size=3, recipe="pipe"))
        r = s.analyze()
        self.assertEqual(r["production"]["theoretical"]["gross_production"], {})
        self.assertLessEqual({"unknown-recipe", "no-recipe", "parameter-recipe", "quality", "wrong-machine",
                              "unknown-module", "unknown-entity"}, codes(r))
        self.assertEqual(r["production"]["coverage"], {"machines": 6, "with_rates": 0})
        self.assertEqual(r["compatibility"]["readiness"], "unsupported")

    def test_built_in_tables_work_without_a_snapshot(self):
        r = analyze(gears().record())
        self.assertEqual(r["production"]["theoretical"]["gross_production"], {"iron-gear-wheel": "90"})
        self.assertEqual(r["prototypes"]["kind"], "built-in")

    def test_furnaces_are_not_guessed_but_can_be_annotated(self):
        s = Sheet("Iron smelting").belt(0, 0, E, 2)
        s.add("inserter", 0, 1, N).add("stone-furnace", 0, 2, size=2).add("inserter", 0, 4, N).belt(0, 5, E, 2)
        r = s.analyze()
        self.assertEqual(r["production"]["theoretical"]["gross_production"], {})
        self.assertIn("furnace-recipe-open", codes(r))
        self.assertEqual(r["production"]["furnace_options"]["stone-furnace"],
                         {"count": 1, "per_min": {"copper-plate": "75/4", "iron-plate": "75/4"}})
        self.assertEqual(names(r), ["smelting"])
        self.assertEqual(r["compatibility"]["readiness"], "manual_annotation")
        r = s.analyze(annotations=dict(recipes={"stone-furnace": "iron-plate"}))
        self.assertEqual(r["production"]["theoretical"]["gross_production"], {"iron-plate": "75/4"})
        self.assertIn("fuel-not-counted", codes(r))


class InterfaceTests(unittest.TestCase):
    def test_belt_ports(self):
        ports = strong(gears().analyze())
        self.assertEqual([(p["kind"], p["position"], p["normal"], p["items"]) for p in ports],
                         [("in", [0, .5], [-1, 0], ["iron-plate"]), ("out", [3, 6.5], [1, 0], ["iron-gear-wheel"])])
        self.assertEqual({p["capacity_per_min"] for p in ports}, {"900"})
        self.assertEqual([p["machines"] for p in ports], [1, 1])
        self.assertEqual(gears().analyze()["interfaces"]["verified"], [])

    def test_checked_layouts_give_back_their_own_ports(self):
        for product in PRODUCTS:
            for turn in (0, 90):
                with self.subTest(product=product, turn=turn):
                    expected = {(p["kind"], *p["position"], *p["normal"]): sorted(p["items"])
                                for p in layout(product, turn)["ports"]}
                    r = analyze(from_layout(product, turn))
                    found = {(p["kind"], *p["position"], *p["normal"]): p["items"]
                             for p in r["interfaces"]["candidates"]
                             if p["medium"] in ("belt", "pipe") and p["confidence"] != "low"}
                    self.assertEqual(found.keys(), expected.keys())
                    for key, items in found.items():
                        self.assertIn(items, (None, expected[key]))

    def test_checked_layout_materials_and_rates(self):
        for product in ("iron-gear-wheel", "copper-cable", CIRCUIT, "automation-science-pack"):
            r = analyze(from_layout(product))
            self.assertNotIn(None, [p["items"] for p in strong(r)], product)
        for product in PRODUCTS:
            made = analyze(from_layout(product))["production"]["theoretical"]["gross_production"]
            self.assertEqual({k: float(F(v)) for k, v in made.items()},
                             {k: s["craft_ceiling_per_min"] for k, s in layout(product)["steps"].items()})

    def test_two_supply_belts_stay_unknown(self):
        s = Sheet().belt(0, 0, E, 3).belt(0, 1, E, 3)
        s.add("long-handed-inserter", 0, 2, N).add("inserter", 2, 2, N)
        s.add("assembling-machine-2", 0, 3, size=3, recipe="automation-science-pack")
        s.add("inserter", 1, 6, N).belt(0, 7, E, 3)
        incoming = [p for p in strong(s.analyze()) if p["kind"] == "in"]
        self.assertEqual([p["items"] for p in incoming], [None, None])
        self.assertEqual(incoming[0]["possible_items"], ["copper-plate", "iron-gear-wheel"])

    def test_undergrounds_and_splitters(self):
        s = (Sheet().belt(0, 0, E, 1).add("underground-belt", 1, 0, E, type="input")
             .add("underground-belt", 6, 0, E, type="output").add("splitter", 7, 0, E, size=(1, 2))
             .belt(8, 0, E, 1).belt(8, 1, E, 1))
        r = s.analyze()
        self.assertEqual([(p["kind"], p["position"]) for p in strong(r)],
                         [("in", [0, .5]), ("out", [9, .5]), ("out", [9, 1.5])])
        self.assertEqual((r["logistics"]["belts"]["underground_pairs"], r["logistics"]["belts"]["segments"]), (1, 1))
        far = Sheet().add("underground-belt", 0, 0, E, type="input").add("underground-belt", 6, 0, E, type="output")
        self.assertEqual(far.analyze()["logistics"]["belts"]["underground_pairs"], 0)

    def test_inside_ends_are_not_ports(self):
        s = gears().add("steel-chest", -1, 0).add("steel-chest", 3, 6)
        self.assertEqual(strong(s.analyze()), [])

    def test_chests_logistics_trains_and_reach_outside(self):
        s = (Sheet().add("requester-chest", 1, 0, request_filters=dict(sections=[dict(index=1, filters=[
            dict(index=1, name="iron-plate", count=100)])])).cell(0, "iron-gear-wheel").add("passive-provider-chest", 1, 6))
        ports = strong(s.analyze(), "logistic")
        self.assertEqual([(p["kind"], p["items"]) for p in ports], [("in", ["iron-plate"]), ("out", ["iron-gear-wheel"])])
        s = Sheet().cell(0, "iron-gear-wheel").add("straight-rail", 1, 6, E, size=2).add("steel-chest", 1, 0)
        r = s.analyze()
        train, = [p for p in r["interfaces"]["candidates"] if p["medium"] == "train"]
        self.assertEqual((train["kind"], train["items"]), ("out", ["iron-gear-wheel"]))
        self.assertIn("train-stations", names(r))
        r = Sheet().cell(0, "iron-gear-wheel").analyze()
        self.assertEqual({p["kind"] for p in r["interfaces"]["candidates"] if p["medium"] == "inserter"}, {"in", "out"})

    def test_annotations_verify_ports_without_changing_the_record(self):
        record = gears().record()
        before = copy.deepcopy(record)
        notes = dict(ports=[dict(position=[0, .5], kind="in", items=["iron-plate"], note="Checked by hand"),
                            dict(position=[50, 50], kind="in", items=["coal"])])
        r = analyze(record, STOCK, annotations=notes)
        self.assertEqual(record, before)
        port, = r["interfaces"]["verified"]
        self.assertEqual((port["position"], port["status"], port["items"]), ([0, .5], "verified", ["iron-plate"]))
        self.assertNotIn([0, .5], [p["position"] for p in r["interfaces"]["candidates"]])
        self.assertIn("annotation-unmatched", codes(r))


    def test_drills_fill_belts(self):
        s = Sheet().belt(3, 0, S, 6).add("electric-mining-drill", 0, 0, E, size=3).add("burner-mining-drill", 4, 3, W, size=2)
        r = s.analyze()
        self.assertEqual([(p["kind"], p["position"]) for p in strong(r)], [("out", [3.5, 6])])
        self.assertEqual(r["logistics"]["coverage"]["drills_linked"], 2)

    def test_tunnel_towards_a_neighbouring_copy(self):
        s = Sheet().belt(4, 0, N, 1).add("underground-belt", 3, 0, W, type="output").belt(2, 0, W, 3)
        entry, = [p for p in s.analyze()["interfaces"]["candidates"] if p["transport"] == "underground-belt"]
        self.assertEqual((entry["kind"], entry["position"], entry["normal"], entry["confidence"]),
                         ("in", [4, .5], [1, 0], "medium"))
        self.assertNotIn("underground-unpaired", findings(s.analyze()))

    def test_marker_in_a_belt_mouth_is_a_hint_only(self):
        for away in (1, 3):
            s = Sheet().belt(0, 0, E, 3).add("constant-combinator", -away, 0, control_behavior=dict(sections=dict(
                sections=[dict(index=1, filters=[dict(index=1, name="coal", count=1)])])))
            entry, = [p for p in s.analyze()["interfaces"]["candidates"] if p["kind"] == "in"]
            self.assertEqual((entry["confidence"], entry["items"], entry["possible_items"]), ("medium", None, ["coal"]))
            self.assertNotIn("circuit-network", s.analyze()["unsupported"])

    def test_buffer_chest_leaves_one_material_for_the_belt(self):
        s = (Sheet().add("assembling-machine-2", 0, 0, size=3, recipe="copper-cable").add("inserter", 3, 1, W)
             .add("iron-chest", 4, 1).add("inserter", 5, 1, W).add("assembling-machine-2", 6, 0, size=3, recipe=CIRCUIT)
             .add("inserter", 7, 3, S).belt(6, 4, E, 3))
        r = s.analyze()
        entry, = [p for p in r["interfaces"]["candidates"] if p["medium"] == "belt" and p["kind"] == "in"]
        self.assertEqual(entry["items"], ["iron-plate"])
        self.assertEqual({m["operation"] for m in r["production"]["machines"]}, {"continuous"})


class LogisticsTests(unittest.TestCase):
    def test_disconnected_machine_and_section(self):
        s = gears().add("assembling-machine-2", 10, 0, size=3, recipe="pipe")
        r = s.analyze()
        self.assertIn("machine-disconnected", findings(r))
        self.assertEqual(r["logistics"]["sections"], 2)
        self.assertNotIn("machine-disconnected", findings(gears().analyze()))

    def test_belt_without_source(self):
        s = gears().add("steel-chest", -1, 0)
        self.assertIn("belt-without-source", findings(s.analyze()))

    def test_known_limits_of_checked_layouts(self):
        # PRODUCTION_LAYOUTS.md: cable feeds only 180 of 270 circuits, and 1,080 cable exceeds one 900 belt.
        limited = analyze(from_layout(CIRCUIT))["production"]["logistics_limited"]
        self.assertEqual((limited["established"], limited["rates"], limited["limited_by"]),
                         (True, {CIRCUIT: "180"}, "copper-cable"))
        cable = analyze(from_layout("copper-cable"))
        self.assertIn("belt-over-capacity", findings(cable))
        self.assertEqual(cable["production"]["logistics_limited"]["rates"], {"copper-cable": "900"})

    def test_limit_is_not_established_when_connections_are_unknown(self):
        s = Sheet().add("assembling-machine-2", 0, 0, size=3, recipe="pipe")
        self.assertFalse(s.analyze()["production"]["logistics_limited"]["established"])


class ClassificationTests(unittest.TestCase):
    def test_production_kinds(self):
        self.assertEqual(names(gears().analyze()), ["intermediate"])
        self.assertEqual(names(Sheet().cell(0, "automation-science-pack").analyze()), ["science"])
        self.assertEqual(names(Sheet().cell(0, "transport-belt").analyze()), ["finished-items"])

    def mall(self, **fields):
        s = Sheet("Whatever")
        for i, product in enumerate(("transport-belt", "inserter", "pipe", "iron-chest", "stone-furnace")):
            s.cell(4 * i, product).add("iron-chest", 4 * i + 1, 6, **fields)
        return s

    def test_mall_and_its_operation(self):
        r = self.mall(bar=2).analyze()
        self.assertEqual(names(r)[0], "mall")
        self.assertIn("mall-not-continuous", codes(r))
        self.assertEqual({m["operation"] for m in r["production"]["machines"]}, {"conditional"})

    def test_infrastructure(self):
        balancer = Sheet().belt(0, 0, E, 1).belt(0, 1, E, 1).add("splitter", 1, 0, E, size=(1, 2))
        cases = {
            "belt-logistics": balancer.belt(2, 0, E, 1).belt(2, 1, E, 1),
            "mining": Sheet().add("electric-mining-drill", 0, 0, E, size=3).belt(3, 1, S, 3),
            "railway": Sheet().add("straight-rail", 0, 0, size=2).add("straight-rail", 0, 2, size=2).add("rail-signal", 2, 0),
            "railway ": Sheet().add("cargo-wagon", 0, 0, size=(2, 5)),
            "power": Sheet().add("solar-panel", 0, 0, size=3).add("accumulator", 3, 0, size=2),
            "defense": Sheet().add("gun-turret", 0, 0, size=2).add("stone-wall", 3, 0),
        }
        for category, sheet in cases.items():
            r = sheet.analyze()
            self.assertEqual(names(r), [category.strip()])
            self.assertEqual(r["compatibility"]["readiness"], "unsupported")
            self.assertTrue(r["classification"][0]["evidence"])

    def test_mixed_and_unknown(self):
        s = Sheet().cell(0, "automation-science-pack").cell(4, "transport-belt")
        for i in range(3):
            s.add("solar-panel", 10 + 3 * i, 0, size=3).add("gun-turret", 10 + 2 * i, 4, size=2)
        self.assertIn("mixed", names(s.analyze()))
        self.assertEqual(names(Sheet().analyze()), ["unknown"])
        self.assertEqual(names(Sheet().add("mod-thing", 0, 0).analyze()), ["unknown"])

    def test_labels_support_but_never_decide(self):
        plain, named = gears().analyze(), gears()
        named.label, named.path = "Rail station", ("Defense",)
        self.assertEqual(names(named.analyze()), names(plain))
        self.assertEqual(names(Sheet("Iron smelting").analyze()), ["unknown"])


class CompatibilityTests(unittest.TestCase):
    def test_ready_and_proposal(self):
        r = gears().analyze()["compatibility"]
        self.assertEqual((r["readiness"], r["blockers"]), ("ready", []))
        p = r["proposal"]
        self.assertEqual((p["registered"], p["product"], p["rate"], p["size"], p["orientations"]),
                         (False, "iron-gear-wheel", "90", [3, 7], [0, 90]))
        self.assertEqual(p["steps"], {"iron-gear-wheel": {"machine": "assembling-machine-2", "machines": 1}})
        self.assertEqual({(q["kind"], q["medium"]) for q in p["ports"]}, {("in", "belt"), ("out", "belt")})

    def test_unknown_material_needs_annotation(self):
        r = analyze(from_layout("advanced-circuit"))["compatibility"]
        self.assertEqual(r["readiness"], "manual_annotation")
        self.assertTrue(any("material" in b for b in r["blockers"]))

    def test_unsupported_parts_make_it_partial(self):
        r = gears().add("arithmetic-combinator", 8, 0, size=(1, 2)).analyze()
        self.assertEqual(r["compatibility"]["readiness"], "partial")
        self.assertIn("circuit-network", r["unsupported"])

    def test_support_and_passing_belts_do_not_block(self):
        s = gears().belt(0, 8, E, 3).add("roboport", 4, 1, size=4).add("small-lamp", 4, 0)
        r = s.analyze()
        self.assertEqual(r["compatibility"]["readiness"], "ready", r["compatibility"]["blockers"])
        self.assertEqual(sorted(p["position"] for p in r["interfaces"]["candidates"]
                                if p["medium"] == "belt" and not p["connected_to_production"]), [[0, 8.5], [3, 8.5]])
        self.assertEqual(len(r["compatibility"]["proposal"]["ports"]), 2)

    def test_technologies(self):
        r = Sheet().cell(0, CIRCUIT).analyze()
        self.assertEqual(r["compatibility"]["technologies"], ["electronics"])


class OutputTests(unittest.TestCase):
    def test_versioned_deterministic_json(self):
        record = gears().record(source=dict(book="private"), diagnostics=["kept by the importer"])
        a = json.dumps(analyze(record, STOCK), allow_nan=False)
        self.assertEqual(a, json.dumps(analyze(copy.deepcopy(record), STOCK), allow_nan=False))
        record["entities"].reverse()
        self.assertEqual(a, json.dumps(analyze(record, STOCK), allow_nan=False))
        r = json.loads(a)
        self.assertEqual((r["schema"], r["blueprint_id"]), (SCHEMA, "bp-1"))
        self.assertNotIn("private", a)
        self.assertTrue(r["limitations"])

    def test_importer_item(self):
        # The shape BlueprintCatalog.get returns: geometry in layout, settings in the original, 1.x names untouched.
        rows = [
            dict(entity_number=7, name="assembling-machine-3", position=dict(x=1.5, y=3.5), recipe="inserter",
                 items={"effectivity-module": 1, "speed-module": 1}),
            dict(entity_number=9, name="filter-inserter", position=dict(x=1.5, y=1.5), direction=4,
                 filters=[dict(index=1, name="stack-inserter")]),
            dict(entity_number=10, name="logistic-chest-requester", position=dict(x=1.5, y=.5),
                 request_filters=[dict(index=1, name="iron-plate", count=50)])]
        entry = dict(id="abc", name="Untitled blueprint", path=["Kit", "Mall"], major=1, warnings=[],
                     original=dict(blueprint=dict(item="blueprint", entities=rows)),
                     layout=dict(tiles=[], entities=[dict(id=e["entity_number"], name=e["name"], x=e["position"]["x"] + 10,
                                 y=e["position"]["y"], width=1, height=1, direction=e.get("direction", 0) * 2)
                                 for e in rows]))
        before = copy.deepcopy(entry)
        record = from_importer(entry)
        self.assertEqual(entry, before)
        self.assertEqual((record["id"], record["label"], record["path"]), ("abc", "", ["Kit", "Mall"]))
        machine, arm, chest = record["entities"]
        self.assertEqual((machine["position"], machine["items"]),
                         (dict(x=11.5, y=3.5), {"efficiency-module": 1, "speed-module": 1}))
        self.assertEqual((arm["name"], arm["direction"], arm["filters"][0]["name"]), ("fast-inserter", 8, "bulk-inserter"))
        self.assertEqual(chest["name"], "requester-chest")
        self.assertEqual(analyze(record, STOCK)["production"]["machines"][0]["speed"], "3/2")
        entry["major"] = 2
        self.assertEqual(from_importer(entry)["entities"][1]["name"], "filter-inserter")

    def test_bad_records(self):
        for change in (dict(id=""), dict(entities=None), dict(entities=[dict(name="pipe")]),
                       dict(entities=[dict(name="pipe", position=dict(x=0, y=0), direction=17)])):
            with self.assertRaises(ValueError):
                analyze(dict(gears().record(), **change))


if __name__ == "__main__":
    unittest.main()
