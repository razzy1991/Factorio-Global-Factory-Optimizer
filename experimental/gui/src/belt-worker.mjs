// One proposal per worker. See routeJob in belts.mjs.
import { routeBelts } from "./belts.mjs";

onmessage = ({ data }) => postMessage(routeBelts(data.plan, data.map, data.options, data.tier));
