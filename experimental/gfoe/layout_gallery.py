"""Print a standalone gallery to stdout using the current GUI canvas renderer."""
import json
from pathlib import Path

from .production_layouts import PRODUCTS, layout


def gallery():
    renderer = Path(__file__).parents[1] / "gui/src/entities.mjs"
    print("""<!doctype html><meta charset="utf-8"><title>Production layouts</title>
<style>
*{box-sizing:border-box} body{margin:36px;background:#101820;color:#eff5fa;font:16px Arial}
h1{font-size:32px;margin:0 0 8px} main{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:24px}
article{background:#1c2a36;border:1px solid #354451;border-radius:12px;padding:18px}
h2{font-size:20px;margin:0 0 10px} span{float:right;color:#aec4d3;font:15px monospace}
canvas{display:block;margin:auto} p{margin:6px 0;color:#bdcfdb;line-height:1.3}
b{color:#6fdfc6} strong{color:#ffca54} button{float:right;padding:8px;cursor:pointer}
@media(max-width:1150px){main{grid-template-columns:repeat(2,1fr)}}
@media(max-width:790px){main{grid-template-columns:1fr}}
</style>
<button>Rotate 90°</button><h1>Production layouts</h1>
<p>Schematic only · No construction or delivery validation · Dimensions in tiles</p>
<p><b>Input</b> and <strong>output</strong> dots mark connections. Purple chests store mall products.
Rates are machine ceilings before supply or transport limits.</p>
<main></main><script type="module">""")
    print(renderer.read_text(encoding="utf-8"))
    print("const layouts =", json.dumps([[layout(item, a) for item in PRODUCTS] for a in (0, 90)]))
    print("""
const main = document.querySelector("main");
const label = id => id.replaceAll("-", " ");
function render(turn) {
  main.replaceChildren();
  for (const p of layouts[turn]) {
    const {width:w, height:h, product, steps, ports} = p;
    const card = document.createElement("article");
    const inputs = [...new Set(ports.filter(q => q.kind === "in").flatMap(q => q.items))];
    const title = label(product);
    card.innerHTML = `<h2><span>${w} × ${h}</span>${title[0].toUpperCase()+title.slice(1)}</h2>
      <canvas width="324" height="290"></canvas>
      <p><b>In</b> ${inputs.map(label).join(" · ")}</p>
      <p><strong>${p.output === "belt" ? "Belt" : "Chests"}</strong> · ${steps[product].machines} ${steps[product].machines === 1 ? "machine" : "machines"} · ${steps[product].craft_ceiling_per_min}/min ceiling</p>`;
    if (steps["copper-cable"] && product === "electronic-circuit") {
      card.innerHTML += "<p>Direct cable supply limits crafting to ≤180/min.</p>";
    }
    main.append(card);
    const ctx = card.querySelector("canvas").getContext("2d");
    const s = 16, x = 162-w*s/2, y = 145-h*s/2;
    ctx.translate(x,y);
    ctx.fillStyle = "#111c25";
    ctx.fillRect(0,0,w*s,h*s);
    ctx.fillStyle = "#253744";
    for (let i=0;i<w;i++) for(let j=0;j<h;j++) ctx.fillRect(i*s,j*s,s-1,s-1);
    drawEntities(ctx, {layout:p}, [0,0,w*s], s);
    for (const q of ports) {
      ctx.fillStyle = q.kind === "in" ? "#6fdfc6" : "#ffca54";
      ctx.beginPath();
      ctx.arc(...q.position.map((v,i) => v*s + 6*q.normal[i]), 5, 0, 2*Math.PI);
      ctx.fill();
    }
  }
  const button = document.querySelector("button");
  button.textContent = turn ? "Reset to 0°" : "Rotate 90°";
  button.onclick = () => render(1-turn);
}
render(0);
if (location.hash === "#print") document.querySelector("button").hidden = true;
</script>""")


if __name__ == "__main__":
    gallery()
