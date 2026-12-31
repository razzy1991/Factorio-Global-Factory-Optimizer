// Time routing in every tier on plans written by fixtures/standin.py --plans FOLDER.
// node tests/bench-belts.mjs FOLDER [repeats]
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { unmetText } from "../src/belt-view.mjs";
import { beltTiers, routeBelts } from "../src/belts.mjs";

const [folder, repeats = 15] = process.argv.slice(2);
const count = (routes, value) => routes.reduce((n, r) => n + Number(value(r)), 0);
console.log("plan | tier | connected / requested | unmet | routes | entities | tunnels | splitters | median (worst) ms | search");
for (const file of readdirSync(folder).filter((f) => f.endsWith(".json")).sort((a, b) => parseInt(a) - parseInt(b))) {
  const { plan, map } = JSON.parse(readFileSync(join(folder, file)));
  for (const tier of beltTiers(plan.districts.policy.belt)) {
    const times = [];
    let r;
    for (let i = 0; i < repeats; i++) times.push((r = routeBelts(plan, map, {}, tier)).ms);
    times.sort((a, b) => a - b);
    console.log([file, tier.name, `${r.totals.connected} / ${r.totals.requested}`, unmetText(r.totals.unmet) || "none", r.routes.length,
      r.count, count(r.routes, (b) => b.undergrounds), count(r.routes, (b) => Boolean(b.join)),
      `${times[times.length >> 1].toFixed(0)} (${times.at(-1).toFixed(0)})`,
      `${r.search.orders} orders, ${r.search.visited} steps${r.search.limited ? ", limit" : ""}`].join(" | "));
  }
}
