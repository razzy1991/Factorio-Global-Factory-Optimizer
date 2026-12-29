// Headless adapters for the pinned offline releases. No browser, save or deployment API.
const fs = require('node:fs');
const crypto = require('node:crypto');
const path = require('node:path');
const assert = require('node:assert/strict');
const readline = require('node:readline');

function release(root, file, digest) {
    const bytes = fs.readFileSync(path.join(root, file));
    assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'), digest, file);
    return bytes.toString('utf8');
}

function smelter(root, map, plan, catalog, cliffs) {
    const html = release(root, 'Factorio Smelter Optimizer/dist/smelter-optimizer-v0.2.0.html',
        '9a8081515d1d0b0b586feebfeace98fa826f914e9598e2168081ba40f20325a5');
    // Load the release's pure geometry, district and export routines without UI startup.
    const section = (start, end) => {
        const a = html.indexOf(start), b = html.indexOf(end, a);
        assert(a >= 0 && b > a);
        return html.slice(a, b);
    };
    const code = section('const resource=', 'let M,terrain') +
        section('function normalize(', 'function setMap(') +
        section('let free, approved=', 'function search(') +
        section('function construction(', 'async function mvpEncode(');
    const api = new Function('catalog', 'M', code + `
        return {normalize, buildTerrain, occupancy, allowed, geometry, demand, importRail,
            blueprint, designs, get rail() { return rail; }, overlap,
            init(grid, areas) { free=grid; zones=areas; },
            exportPlan(list) { approved=list; return construction(list); }};
    `)(catalog.blueprints, map);
    const terrain = api.buildTerrain(api.normalize(map));
    const removable = new Set(['trees', 'rock', ...(cliffs ? ['cliff'] : [])]);
    const protectedTerrain = {boxes: terrain.boxes.filter(o => !removable.has(o.kind))};
    const zones = [...(map.zones || []), ...(map.protected_zones || [])].map(z => z.box || z);
    api.init(api.occupancy(map, protectedTerrain), zones);
    api.importRail(plan);
    const design = api.designs[0];
    assert.deepEqual([design.w, design.h, design.f, design.rects.length], [11, 55, 48, 348]);

    function fit(bank) {
        const {x, y, turn: rot, built: n, spare: reserve} = bank;
        const g = api.geometry({type: 0, n}, rot, rot % 2 ? 1 : n + reserve, reserve);
        const box = [x, y, x + g.W, y + g.H];
        if (!api.allowed(box)) {
            const envelope = api.rail.find(b => api.overlap(b, box));
            return envelope ? {conflict: 'railway envelope', box, envelope}
                : {conflict: 'smelter terrain or protected zone', box};
        }
        const modules = g.modules.map((m, i) => {
            const left = x + m.x, top = y + m.y;
            const ports = m.ports.map(p => ({...p, position: [x + p.position[0], y + p.position[1]]}));
            return {box: [left, top, left + m.w, top + m.h], ports, reserved: i >= n};
        });
        return {box, modules};
    }
    function exportPlan(banks) {
        const rows = banks.map(b => {
            const {x, y, turn: rot, built: n, spare: reserve, product} = b;
            const g = api.geometry({type: 0, n}, rot, rot % 2 ? 1 : n + reserve, reserve);
            return {...g, x, y, rot, n, product, type: 0, box: [x,y,x+g.W,y+g.H]};
        });
        const construction = api.exportPlan(rows);
        const blueprint = api.blueprint(construction);
        return {construction, blueprint, rates: ['iron','copper'].map(product =>
            api.demand(product, 15, 0))};
    }
    return {fit, exportPlan};
}

function railway(root, map, plan, preview, cliffs) {
    const html = release(root, 'dist/railway-optimizer-v0.15.2.html',
        '61ba544bcb2337d4878716e3f2bfc321b2433819f08f3f8c8bc1c9faafc814f2');
    const source = JSON.parse(html.split('const physicalWorkerSource=')[1].split('\n')[0].trim().slice(0,-1));
    const worker = new Function('let onmessage;' + source + ';return {require,audit6,networkPath}')();
    const g = worker.require('./rail-geometry-engine-v0.8.1');
    const ground = worker.require('./rail-terrain-dev').terrain(map);
    const bend = worker.require('./rail-dual-bend-dev');
    const report = preview.junctionReport;
    const sites = new Map(preview.sites.map(s => [s.id, s]));
    const routes = new Map(preview.routes.map(r => [r.id, r]));
    const key = q => [q.key, q.x, q.y].join(':');
    const reserved = new Map(), seams = new Map(), tracks = new Map();
    const add = q => reserved.set(key(q), q);
    const results = report.order.map(id => [id, routes.get(id).result]);
    for (const [, r] of results) {
        for (const q of [...r.forward, ...r.returnLane, ...(r.networkRails || [])]) add(q);
    }
    for (const j of report.placed) j.rails.forEach(add);
    for (const link of report.links) [...link.forward, ...link.returnLane].forEach(add);
    assert.equal(reserved.size, report.audit.unique);
    const stations = [];
    for (const s of sites.values()) {
        stations.push(...s.boxes);
        assert(g.validate(s.rails) && g.validate([s.rails.at(-1),s.start]) && g.validate([s.goal,s.rails[0]]));
        if (s.bypass) assert(g.validate([s.backGoal,...s.bypass,s.backStart]));
        for (const q of [s.start,s.goal,s.backStart,s.backGoal].filter(Boolean)) seams.set(key(q),s);
        for (const q of [...s.rails,...(s.bypass || [])]) {
            assert(!tracks.has(key(q)) && !reserved.has(key(q)));
            tracks.set(key(q), q);
        }
    }
    const guides = preview.routes.map(r => {
        const src = sites.get('load:'+r.id), dst = sites.get(r.destinationId);
        const end = dst.far === src.id ? dst.backGoal : dst.goal;
        return {...r, path: [[src.start.x,src.start.y], ...r.physicalPath, [end.x,end.y]]};
    });
    const state = {report, results, reserved: [...reserved.values()]};
    const audit = worker.audit6({raw: map, stations, seams, routes: guides,
        cliffs: cliffs ? 'free' : 'block'}, state);
    // Isolate geometry errors from the policy rejection. The strict audit remains authoritative.
    const geometry = audit.errors.length
        ? worker.audit6({raw: map, stations, seams, routes: guides, cliffs:'free'}, state)
        : audit;
    const all = [...reserved.values(), ...tracks.values()];
    const railEntities = plan.entities.filter(e => /-rail(?:-[ab])?$/.test(e.name));
    const signature = e => [e.name,e.position.x,e.position.y,e.direction].join(':');
    assert.deepEqual(all.flatMap(q => g.entities([q])).map(signature).sort(), railEntities.map(signature).sort());
    const signals = plan.entities.filter(e => /rail-(chain-)?signal/.test(e.name));
    assert.deepEqual(report.signaling.signals.map(signature).sort(), signals.map(signature).sort());
    assert(!report.signaling.partial && !report.signaling.errors.length);

    // FRO's terrain index omits ghosts, stops, rolling stock and signals.
    const extras = ['entity_ghosts','rail_signals','train_stops','rolling_stock']
        .flatMap(k => map[k].map(e => ({kind:k, box:e.box})));
    for (const z of [...(map.zones || []), ...(map.protected_zones || [])])
        extras.push({kind:'protected_zone', box:z.box || z});
    const overlap = (a,b) => a[0]<b[2] && a[2]>b[0] && a[1]<b[3] && a[3]>b[1];
    const lo = map.bounds.left_top, hi = map.bounds.right_bottom;
    const clearance = {trees:[], rocks:[], cliffs:[]};
    function check(box, hits, id) {
        if (box[0]<lo.x || box[1]<lo.y || box[2]>hi.x || box[3]>hi.y) hits.push('unknown');
        for (const e of extras) if (overlap(box,e.box)) hits.push(e.kind);
        for (const kind of ['trees','rocks','cliffs']) if (hits.includes(kind)) clearance[kind].push(id);
        return hits.filter(t => t !== 'trees' && t !== 'rocks' && !(cliffs && t === 'cliffs'));
    }
    const blocked = new Map();
    for (const q of all) {
        const points = [...bend.box(q), ...g.catalog[q.key].ends.map(e => [q.x+e.p[0],q.y+e.p[1]])];
        const xs = points.map(p=>p[0]), ys = points.map(p=>p[1]);
        const box = [Math.min(...xs)-1,Math.min(...ys)-1,Math.max(...xs)+1,Math.max(...ys)+1];
        const hits = check(box, ground.check(q), key(q));
        if (hits.length) blocked.set(key(q), hits);
    }
    const stationConflicts = {};
    for (const s of sites.values()) {
        const hits = s.boxes.flatMap(b => check(b,ground.checkBox(b),s.id));
        if (hits.length) stationConflicts[s.id] = [...new Set(hits)];
    }
    const signalConflicts = [];
    for (const e of signals) {
        const {x,y} = e.position, box = [x-.5,y-.5,x+.5,y+.5];
        const hits = check(box,ground.checkBox(box),e.id);
        if (hits.length) signalConflicts.push({id:e.id,hits});
    }
    const portAccess = {};
    for (const p of plan.stationPorts) {
        const [x,y] = p.position;
        const [dx,dy] = [[0,-1],[1,0],[0,1],[-1,0]][p.facing/4];
        const box = [x+dx-.5,y+dy-.5,x+dx+.5,y+dy+.5];
        const hits = check(box,ground.checkBox(box),p.entityId);
        portAccess[p.entityId] = {box, conflicts:hits};
    }
    const services = {};
    for (const r of routes.values()) {
        const src = sites.get('load:'+r.id), dst = sites.get(r.destinationId);
        const forward = worker.networkPath(g,all,src.start,dst.goal);
        const back = worker.networkPath(g,all,dst.start,src.goal);
        assert(forward && back && g.validate([...src.rails,...forward,...dst.rails,...back])
            && g.validate([back.at(-1),src.rails[0]]), r.id);
        const circuit = [...src.rails,...forward,...dst.rails,...back];
        services[r.id] = {forward:forward.length, return:back.length,
            blocked_rails:[...new Set(circuit.map(key).filter(k => blocked.has(k)))]};
    }
    return {audit_errors:[...new Set(audit.errors)], geometry_errors:geometry.errors,
        rail_count:all.length, signal_count:signals.length,
        blocked_rails:Object.fromEntries(blocked), station_conflicts:stationConflicts,
        signal_conflicts:signalConflicts, port_access:portAccess, clearance, services};
}

let fitter;
const lines = readline.createInterface({input:process.stdin});
lines.on('line', line => {
    const request = JSON.parse(line);
    let output;
    if (!fitter) {
        const {root,map,plan,preview,catalog,cliffs} = request;
        fitter = smelter(root,map,plan,catalog,cliffs);
        output = railway(root,map,plan,preview,cliffs);
    } else if (request.banks) {
        output = fitter.exportPlan(request.banks);
    } else {
        output = fitter.fit(request);
    }
    process.stdout.write(JSON.stringify(output)+'\n');
});
