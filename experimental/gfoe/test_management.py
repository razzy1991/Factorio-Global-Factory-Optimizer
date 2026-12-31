"""3C.1 replay against the public synthetic factory, through the JSON endpoint."""
import json
import unittest

from .api import dispatch
from .engine_fixtures import requests, world

PLATE, CIRCUIT = "iron-plate", "electronic-circuit"
IRON, COPPER = "iron-ore", "copper-ore"
LOCK = "iron-plate-1"


def add(product, rate=900):
    return dict(action="add", product=product, rate=rate)


def post(data):
    status, plan = dispatch("POST", "/api/engine/plan", json.dumps(data).encode())
    return status, json.loads(json.dumps(plan, allow_nan=False))


class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.data = next(requests())[1]
        self.request = self.data["production_request"]
        self.state = None

    def edit(self, op=None, status=200, **more):
        if self.state is not None:
            more["state"] = self.state
        if op is not None:
            more["operation"] = op
        code, plan = post(dict(self.data, management=more))
        self.assertEqual(code, status)
        self.state = plan["management"]["state"]
        return plan

    def test_reference_sequence(self):
        first = self.edit(locked=[LOCK])
        held = self.state["districts"][LOCK]
        self.assertEqual(self.edit()["management"]["changed"], [])
        self.assertEqual(first["requirements"]["products"][PLATE]["gross_required"], "2700")
        for op, iron, copper, excess in [
            (add(PLATE), 2700, 1350, 0),
            (add(CIRCUIT), 2700, 1350, 0),
            (dict(action="duplicate", id="manual-2"), 3600, 2700, 900),
            (dict(action="remove", id="manual-3"), 2700, 1350, 0)
        ]:
            plan = self.edit(op)
            self.assertEqual(plan["status"], "complete")
            self.assertEqual(self.state["districts"][LOCK], held)
            self.assertTrue(self.state["districts"]["manual-1"]["explicit"])
            self.assertEqual(plan["targets"][PLATE]["requested"], "1800")
            self.assertEqual(plan["targets"][CIRCUIT]["requested"], "900")
            rows = plan["requirements"]["products"]
            self.assertEqual(rows[PLATE]["internal_consumption"], str(900 + excess))
            self.assertEqual(rows[CIRCUIT].get("excess_output", "0"), str(excess))
            self.assertEqual(rows["copper-cable"]["new_production"], str(copper * 2))
            raw = plan["requirements"]["raw"]
            self.assertEqual((raw[IRON]["required"], raw[COPPER]["required"]), (str(iron), str(copper)))
            self.assertEqual(plan["districts"]["policy"]["belt"], 900)
            self.assertEqual(plan["engine"], "gfoe-engine/0.1")
            self.assertTrue(plan["management"]["affected_links"])
            for link in plan["districts"]["links"]:
                self.assertEqual(link.keys(), {"from", "to", "item", "rate", "belts"})
            if excess:
                two, three = (self.state["districts"][key] for key in ("manual-2", "manual-3"))
                self.assertEqual(two["rates"], three["rates"])
                self.assertEqual(two["shape"], three["shape"])
                self.assertNotEqual(two["point"], three["point"])
                self.assertEqual(sum(l["rate"] for l in plan["districts"]["links"]
                                     if l["to"] == "target" and l["item"] == CIRCUIT), 900)
        self.assertNotIn("manual-3", self.state["districts"])
        self.assertIn("manual-3", plan["management"]["changed"])
        self.assertTrue(any(link["to"] == "manual-3" and link["item"] == PLATE
                            for link in plan["management"]["affected_links"]))
        again = self.edit()["management"]
        self.assertEqual((again["changed"], again["affected_links"]), ([], []))
        self.edit(dict(action="duplicate", id="manual-2"))
        self.assertIn("manual-4", self.state["districts"])

    def test_ordinary_contract_and_ports(self):
        _, baseline = post(self.data)
        self.assertNotIn("management", baseline)
        self.assertNotIn("explicit", baseline["instances"][0])
        start = self.edit()
        start.pop("management")
        for instance in start["instances"]:
            self.assertFalse(instance.pop("explicit"))
        self.assertEqual(start, baseline)
        plan = self.edit(add(CIRCUIT))
        def circuit(result):
            return next(d for d in result["districts"]["districts"] if d.get("schematic"))
        before, after = circuit(baseline), circuit(plan)
        for field in ("inputs", "outputs", "schematic"):
            self.assertEqual(before[field], after[field])
        self.assertTrue(after["schematic"]["ports_required"])

    def test_holds_reservations_and_conflicts(self):
        self.edit()
        point = self.state["districts"][LOCK]["point"]
        for guard in ("locked", "built", "protected"):
            with self.subTest(guard=guard), self.assertRaisesRegex(ValueError, "held"):
                self.edit(dict(action="remove", id=LOCK), **{guard: [LOCK]})
        self.data["options"] = dict(fixed={LOCK: point}, reserved=[dict(x=130, y=120, width=4, height=6)])
        self.edit(add(PLATE))
        self.data.pop("options")
        self.edit()
        self.assertEqual(self.state["districts"][LOCK]["point"], point)
        self.assertEqual(self.state["options"]["reserved"][0]["x"], 130)
        self.data["options"] = dict(reserved=[dict(x=point["x"], y=point["y"], width=2, height=2)])
        with self.assertRaisesRegex(ValueError, LOCK):
            self.edit()
        self.data.pop("options")
        self.request["machines"] = dict(smelting="steel-furnace")
        with self.assertRaisesRegex(ValueError, "held footprint"):
            self.edit()

    def test_release_fixed_and_reposition_preserve_unrelated_reservations(self):
        self.edit()
        point = self.state["districts"][LOCK]["point"]
        reservation = dict(x=130, y=120, width=4, height=6)
        self.data["options"] = dict(fixed={LOCK: point}, reserved=[reservation])
        self.edit()
        self.data.pop("options")
        for guard in ("built", "protected", "locked"):
            with self.subTest(guard=guard), self.assertRaisesRegex(ValueError, "Cannot release"):
                self.edit(release_fixed=[LOCK], **{guard: [LOCK]})
        self.edit(release_fixed=[LOCK])
        self.assertEqual(self.state["districts"][LOCK]["point"], point)
        self.assertNotIn(LOCK, self.state["options"]["fixed"])
        self.assertEqual(self.state["options"]["reserved"], [reservation])
        self.edit(reposition=[LOCK])
        self.assertEqual(self.state["options"]["reserved"], [reservation])

    def test_copy_of_automatic_source_retains_both(self):
        self.edit()
        source = "electronic-circuit-1"
        self.edit(dict(action="duplicate", id=source))
        again = self.edit()
        rows = self.state["districts"]
        self.assertEqual(rows[source]["rates"], rows["manual-1"]["rates"])
        self.assertFalse(rows[source]["explicit"])
        self.assertTrue(rows["manual-1"]["explicit"])
        self.assertEqual(again["requirements"]["products"][CIRCUIT]["excess_output"], "900")

    def test_unequal_circuit_rates_and_shared_supply_fraction(self):
        # One module makes 180/min. The smallest peer never fills even its busiest port.
        self.request["targets"][CIRCUIT] = 1440
        self.edit(add(CIRCUIT, 900))
        self.edit(add(CIRCUIT, 450))
        full = self.edit(add(CIRCUIT, 90))
        self.assertEqual(full["status"], "complete")
        self.request["raw_limits"] = {COPPER: 1080}
        limited = self.edit(status=422)
        for plan, fraction in ((full, 1), (limited, 0.5)):
            districts = {d["id"]: d for d in plan["districts"]["districts"]}
            links = plan["districts"]["links"]
            for key, rate, repeats, last, peak in [
                ("manual-1", 900, 5, 1, 180),
                ("manual-2", 450, 3, 0.5, 180),
                ("manual-3", 90, 1, 0.5, 90),
            ]:
                with self.subTest(district=key, fraction=fraction):
                    d = districts[key]
                    inputs = {PLATE: rate, "copper-plate": rate * 1.5}
                    self.assertEqual({f["item"]: f["rate"] for f in d["inputs"]}, inputs)
                    self.assertEqual({f["item"]: f["rate"] for f in d["outputs"]}, {CIRCUIT: rate})
                    for item, demand in inputs.items():
                        self.assertEqual(sum(l["rate"] for l in links if l["to"] == key
                                             and l["item"] == item), demand)
                    self.assertEqual([(l["to"], l["rate"]) for l in links if l["from"] == key
                                      and l["item"] == CIRCUIT], [("target", rate)])
                    s = d["schematic"]
                    self.assertEqual((s["requested"], s["achievable"]), (rate, rate * fraction))
                    self.assertEqual((s["repeats"], s["last_utilization"]), (repeats, last))
                    self.assertEqual({(p["kind"], p["item"]): p["planned"] for p in s["ports_required"]},
                                     {("in", PLATE): peak, ("in", "copper-plate"): peak * 1.5,
                                      ("out", CIRCUIT): peak})

    def test_auto_removal_replaced_only_if_needed(self):
        self.edit()
        plan = self.edit(dict(action="remove", id="iron-plate-2"))
        self.assertEqual(plan["requirements"]["products"][PLATE]["districts"],
                         [LOCK, "iron-plate-3", "iron-plate-4"])
        self.assertEqual(plan["targets"][PLATE]["deficit"], "0")

    def test_existing_supply_then_idle_then_automatic(self):
        self.request.update(targets={PLATE: 2200}, existing_supply={PLATE: 300},
                            installed={PLATE: 150}, committed={PLATE: 50})
        plan = self.edit(add(PLATE))
        row = plan["requirements"]["products"][PLATE]
        self.assertEqual((row["directed"], row["existing_supply_used"], row["idle_capacity_used"],
                          row["automatic"]), ("900", "300", "100", "900"))
        self.assertEqual(plan["requirements"]["raw"][IRON]["required"], "1900")
        self.request["targets"][PLATE] = 100
        row = self.edit()["requirements"]["products"][PLATE]
        self.assertEqual((row["automatic"], row["excess_output"]), ("0", "800"))

    def test_new_dependency_gross_and_fractional_rate(self):
        self.request.update(targets={PLATE: 1800}, target_basis="gross")
        plan = self.edit(add(CIRCUIT, "361/2"))
        self.assertEqual(plan["targets"][PLATE]["net"], "3239/2")
        self.assertEqual(plan["requirements"]["raw"][COPPER]["required"], "1083/4")
        self.assertNotIn(CIRCUIT, plan["targets"])
        plan = self.edit(dict(action="remove", id="manual-1"))
        self.assertNotIn(COPPER, plan["requirements"]["raw"])

    def test_limits_and_unknown_site(self):
        self.request["raw_limits"] = {IRON: 1800}
        plan = self.edit(add(CIRCUIT), status=422)
        self.assertEqual(plan["production"]["uniform_fraction"], "2/3")
        self.assertEqual(plan["targets"][PLATE]["deficit"], "600")
        self.assertEqual(plan["requirements"]["raw"][IRON]["deficit"], "900")
        self.request.pop("raw_limits")
        self.request["machine_caps"] = {CIRCUIT: 3}
        plan = self.edit(status=422)
        self.assertTrue(any(g["kind"] == "machine_cap" for g in plan["gaps"]["shortfalls"]))
        self.request.pop("machine_caps")
        self.data["map"] = world(64, (-25, -25), (10, 10))
        plan = self.edit()
        self.assertEqual(plan["status"], "partial")
        self.assertIn("manual-1", [g["district"] for g in plan["gaps"]["unplaced"]])

    def test_zero_target_with_constrained_directed_work(self):
        self.request.update(targets={PLATE: 0}, raw_limits={COPPER: 0})
        plan = self.edit(add(CIRCUIT), status=422)
        self.assertEqual(plan["districts"]["shortages"][CIRCUIT], "900")

    def test_directed_cap_with_idle_and_supply(self):
        self.request.update(targets={PLATE: 2200}, existing_supply={PLATE: 300},
                            installed={PLATE: 100}, machine_caps={PLATE: 24})
        plan = self.edit(add(PLATE), status=422)
        # 24 furnaces give 450/min. The aggregate cap binds before the manual minimum does.
        self.assertEqual(plan["production"]["uniform_fraction"], "17/44")
        self.request["targets"][PLATE] = 100
        plan = self.edit(status=422)
        self.assertEqual(plan["production"]["uniform_fraction"], "1/2")
        self.assertEqual(plan["production"]["achievable"]["products"][PLATE]["directed"], "450")

    def test_bad_operations(self):
        for op in (add(IRON), add("plastic-bar"), add(PLATE, 0), add(PLATE, True), add(CIRCUIT, -1),
                   add(CIRCUIT, "1e99"), dict(action="duplicate", id="unknown"), dict(action="reset")):
            with self.subTest(op=op), self.assertRaises(ValueError):
                self.edit(op)
