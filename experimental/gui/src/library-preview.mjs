import { drawEntities } from "./entities.mjs";
import { fitBounds, panBy, screenToWorld, visibleBounds, zoomAt } from "./viewport.mjs";

export function drawLibrary(ctx, layout, view, width, height) {
  const { min_x, min_y, max_x, max_y } = visibleBounds(view, width, height);
  const visible = (e) => e.x + e.width/2 >= min_x && e.y + e.height/2 >= min_y &&
    e.x - e.width/2 <= max_x && e.y - e.height/2 <= max_y;
  const { scale } = view, x = -min_x * scale, y = -min_y * scale;
  ctx.fillStyle = "#344755";
  for (const tile of layout.tiles) {
    if (visible(tile)) ctx.fillRect(x+(tile.x-.5)*scale, y+(tile.y-.5)*scale, Math.max(1, scale), Math.max(1, scale));
  }
  const entities = layout.entities.filter(visible);
  drawEntities(ctx, { library: true, layout: { entities, reserves: [] } }, [x, y, width], scale);
  return entities;
}

export function createPreview(canvas, tools, hover, label) {
  const ctx = canvas.getContext("2d"), hint = hover.textContent;
  let layout, item, view, drag, frame, visible = [];

  function redraw() {
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = null;
      const w = canvas.clientWidth, h = canvas.clientHeight, ratio = devicePixelRatio;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, w, h);
      if (!layout) return;
      const step = view.scale >= 12 ? view.scale : view.scale * Math.ceil(20 / view.scale);
      ctx.fillStyle = "#23303b";
      for (let x = (-view.x*view.scale) % step; x < w; x += step) ctx.fillRect(Math.floor(x), 0, 1, h);
      for (let y = (-view.y*view.scale) % step; y < h; y += step) ctx.fillRect(0, Math.floor(y), w, 1);
      visible = drawLibrary(ctx, layout, view, w, h);
      label.textContent = `${view.scale.toFixed(1)} px/tile`;
    });
  }
  function fit() {
    if (item) view = fitBounds({ min_x: 0, min_y: 0, max_x: item.width, max_y: item.height },
      canvas.clientWidth, canvas.clientHeight, 32);
    redraw();
  }
  new ResizeObserver(() => {
    canvas.width = canvas.clientWidth * devicePixelRatio;
    canvas.height = canvas.clientHeight * devicePixelRatio;
    fit();
  }).observe(canvas);
  function zoom(factor, x = canvas.clientWidth/2, y = canvas.clientHeight/2) {
    if (!layout) return;
    view = zoomAt(view, x, y, factor);
    redraw();
  }
  tools.onclick = ({ target }) => {
    if (target.matches("button")) target.dataset.factor ? zoom(Number(target.dataset.factor)) : fit();
  };
  canvas.onwheel = (event) => {
    event.preventDefault();
    zoom(event.deltaY < 0 ? 1.25 : .8, event.offsetX, event.offsetY);
  };
  canvas.onpointerdown = (event) => {
    if (!layout) return;
    canvas.setPointerCapture(event.pointerId);
    drag = event;
  };
  canvas.onlostpointercapture = () => { drag = null; };
  canvas.onpointerleave = () => { hover.textContent = hint; };
  canvas.onpointermove = (event) => {
    if (!layout) return;
    if (drag) {
      view = panBy(view, event.clientX-drag.clientX, event.clientY-drag.clientY);
      drag = event;
      redraw();
      return;
    }
    const { x, y } = screenToWorld(view, event.offsetX, event.offsetY);
    const e = visible.findLast((e) => Math.abs(e.x-x) <= e.width/2 && Math.abs(e.y-y) <= e.height/2);
    hover.textContent = e ? `${e.name} · ${e.width} × ${e.height} · ${e.confidence}` : hint;
  };
  return (row, data) => {
    item = row;
    layout = data;
    drag = null;
    hover.textContent = hint;
    label.textContent = "";
    tools.hidden = !data;
    fit();
  };
}
