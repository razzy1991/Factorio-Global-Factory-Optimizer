// Coordinates are tile centres in the unturned district. The same transform
// carries the access margin, reserves and all directional glyphs through edits.
export const statusText = {
  schematic: "Schematic · representative only, construction unverified",
  "blueprint-backed": "Blueprint-backed · catalog geometry, arrangement unverified",
  validated: "Validated · plate bank geometry checked for export, operation untested",
};

const ink = "#151b22", steel = "#8797a3", gold = "#ffca54";
const colors = {
  "electronic-circuit": "#63dc84", "copper-cable": "#ff9862",
  "automation-science-pack": "#ff6663", "logistic-science-pack": "#a2e454",
  "iron-gear-wheel": "#cfdee7", "transport-belt": gold, inserter: "#ffa745",
};

const tiers = { "": "#ffca54", "fast-": "#ff6a5e", "express-": "#5db4ff", "turbo-": "#9be05a" };

/** Game-like tier color for any belt, underground belt or splitter name. */
export const beltColor = (name) => tiers[name.match(/^(fast-|express-|turbo-)?/)[0]];

/** `as` may return an entity as built at another belt tier. It never changes the layout itself. */
export function drawEntities(ctx, p, [x, y, width], scale, as = (e) => e) {
  if (!p.layout || (!p.library && scale < 1)) return;
  ctx.save();
  ctx.translate(x + (p.orientation ? width : 0), y);
  if (p.orientation) ctx.rotate(Math.PI / 2);
  ctx.scale(scale, scale);
  const rect = (color, x, y, w, h) => {
    ctx.fillStyle = color;
    ctx.fillRect(x, y, w, h);
  };
  const disc = (color, radius) => {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(0, 0, radius, 0, 2 * Math.PI);
    ctx.fill();
  };
  for (const r of p.layout.reserves) {
    rect("#11233388", r.x, r.y, r.width, r.height);
    ctx.strokeStyle = "#bcd3dd";
    ctx.lineWidth = 1 / scale;
    ctx.setLineDash([.8, .6]);
    ctx.strokeRect(r.x, r.y, r.width, r.height);
    ctx.setLineDash([]);
  }
  for (const planned of p.layout.entities) {
    const e = as(planned);
    const { name, recipe } = e;
    const furnace = name.endsWith("furnace"), assembler = name.startsWith("assembling");
    if (p.library) {
      const belt = name.includes("belt") || name.endsWith("splitter");
      const supported = furnace || assembler || belt || name.includes("inserter") ||
        /chest$|pole$|lamp$/.test(name);
      const unknown = e.confidence === "unknown";
      const w = Math.max(e.width, 1 / scale), h = Math.max(e.height, 1 / scale);
      if (!supported || unknown || scale < 3) {
        const color = unknown ? "#e776a9" : !supported ? "#7c90a7" :
          belt ? beltColor(name) : assembler ? "#4589b5" : furnace ? "#ab7457" : "#d3dce6";
        rect(color, e.x-w/2, e.y-h/2, w, h);
        if (scale >= 3) {
          ctx.strokeStyle = ink;
          ctx.lineWidth = .09;
          ctx.strokeRect(e.x-w/2, e.y-h/2, w, h);
          ctx.beginPath();
          ctx.moveTo(e.x-w/2, e.y+h/2);
          ctx.lineTo(e.x+w/2, e.y-h/2);
          ctx.stroke();
        }
        continue;
      }
    } else if (scale < 3 && !assembler && !furnace) continue;
    ctx.save();
    ctx.translate(e.x, e.y);
    ctx.rotate(e.direction * Math.PI / 8);
    if (p.library) {
      const [w, h] = [4, 12].includes(e.direction) ? [e.height, e.width] : [e.width, e.height];
      const size = furnace && name !== "electric-furnace" ? 2 : furnace || assembler ? 3 : 1;
      ctx.scale(w / (name.endsWith("splitter") ? 2 : size), h / size);
    }
    if (furnace || assembler) {
      const r = furnace && name !== "electric-furnace" ? 1 : 1.5;
      ctx.scale(r, r);
      rect(ink, -1, -1, 2, 2);
      rect(furnace ? "#ab7457" : "#4589b5", -.91, -.91, 1.82, 1.82);
      if (scale >= 5) {
        rect(furnace ? "#edb576" : "#93d0ef", -.9, -.9, 1.8, .14);
        rect("#223341", -.78, -.65, 1.56, 1.43);
        if (furnace) {
          rect(ink, -.58, -.42, 1.16, 1);
          rect("#ff692f", -.49, .03, .98, .45);
          rect("#ffdb73", -.29, -.18, .58, .58);
          rect("#493737", -.49, -.56, .98, .17);
        } else {
          const color = colors[recipe] || "#a4e5f9";
          if (recipe?.endsWith("science-pack")) {
            disc(color, .43);
            rect(color, -.14, -.57, .28, .48);
            rect("#fff", -.2, -.6, .4, .09);
            rect("#fff", -.24, -.06, .09, .2);
          } else {
            for (let i = 0; i < 4; i++) {
              rect(color, -.13, -.58, .26, 1.16);
              ctx.rotate(Math.PI / 4);
            }
            disc(color, .46);
            disc(ink, .21);
          }
        }
      }
    } else if (name.includes("belt") || name.endsWith("splitter")) {
      const w = name.endsWith("splitter") ? 2 : 1, color = beltColor(name);
      rect(ink, -w/2, -.51, w, 1.02);
      rect(e.bridge ? "#9a6be0" : "#5b6366", -w/2 + .11, -.51, w - .22, 1.02);
      if (!name.endsWith("transport-belt")) rect(color, -w/2, .23, w, .18);
      // Tier marks along both edges stay visible when the arrow is too small.
      for (const side of [-w/2 + .11, w/2 - .2]) rect(color, side, -.51, .09, 1.02);
      if (scale >= 7) {
        ctx.strokeStyle = color;
        ctx.lineWidth = .16;
        ctx.beginPath();
        ctx.moveTo(-.3, .12);
        ctx.lineTo(0, -.18);
        ctx.lineTo(.3, .12);
        ctx.stroke();
      }
    } else if (name.includes("inserter")) {
      disc(ink, .46);
      disc(name.startsWith("long") ? "#ff715e" : gold, .31);
      rect(ink, -.13, -.72, .26, .85);
      rect("#fff6c5", -.08, -.68, .16, .74);
      rect(gold, -.24, -.75, .48, .14);
    } else if (name.endsWith("chest")) {
      rect(ink, -.5, -.5, 1, 1);
      rect("#d492ff", -.42, -.42, .84, .84);
      rect(ink, -.42, -.15, .84, .12);
      rect("#fff", -.1, -.13, .2, .22);
    } else {
      disc(ink, .5);
      disc(name.endsWith("lamp") ? "#fffec3" : steel, .32);
      if (name.endsWith("pole")) rect("#dfedf2", -.45, -.08, .9, .16);
    }
    ctx.restore();
  }
  for (const port of p.layout.ports ?? []) {
    const [u, v] = port.position, [dx, dy] = port.normal;
    ctx.save();
    ctx.translate(u, v);
    ctx.rotate(Math.atan2(dy, dx));
    const incoming = port.kind === "in";
    ctx.fillStyle = incoming ? "#65d8ff" : gold;
    ctx.beginPath();
    ctx.moveTo(incoming ? 0 : .95, 0);
    ctx.lineTo(incoming ? .95 : 0, -.56);
    ctx.lineTo(incoming ? .95 : 0, .56);
    ctx.fill();
    ctx.restore();
  }
  ctx.restore();
}
