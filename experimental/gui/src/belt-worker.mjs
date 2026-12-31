// One proposal per worker: the selected tier first, then the others for comparison. See routeJob in belts.mjs.
import { proposals } from "./belts.mjs";

onmessage = ({ data }) => {
  for (const result of proposals(data)) postMessage(result);
};
