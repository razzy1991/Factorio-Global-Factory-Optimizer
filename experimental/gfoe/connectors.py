"""Standalone Construction v1 groups with external seam dependencies."""
import base64
import json
import zlib

from .model import check


def unpack(value, limit=64 * 1024 * 1024):
    """Decode a Factorio exchange string, including books, with bounded expansion."""
    if not value.startswith("0"):
        raise ValueError("Expected a Factorio string starting with 0 or a JSON object")
    stream = zlib.decompressobj()
    try:
        raw = stream.decompress(base64.b64decode(value[1:], validate=True), limit + 1)
    except (ValueError, zlib.error) as exc:
        raise ValueError(f"Invalid blueprint encoding: {exc}") from exc
    if len(raw) > limit:
        raise ValueError("Expanded blueprint exceeds the size limit")
    if not stream.eof or stream.unused_data:
        raise ValueError("Truncated or trailing blueprint data")
    return raw


def decode(value):
    check(value.startswith("0"), "Unknown blueprint format")
    return json.loads(unpack(value))["blueprint"]


def connector_groups(snapshot, routes, station, export):
    from .transfer import check_transfer

    check_transfer(snapshot, routes)
    if not routes:
        return []
    bank = export["construction"]
    check(station["seed"] == bank["seed"] and station["surface"] == bank["surface"] and
          bank["dataset"] in (station["dataset"], station["dataset"].rsplit("-", 1)[0]),
          "Connector dataset mismatch")
    groups = []
    for route in routes:
        a, b = snapshot.ports[route.source], snapshot.ports[route.sink]
        label = f"{b.item} from {a.id} to {b.id}"
        group = f"belt/{a.id}/{b.id}"
        dependencies = []
        for port, plan, kind, direction in ((a, station, "station", a.normal),
                                             (b, bank, "smelter", (b.normal+8)%16)):
            entity = next((e for e in plan["entities"] if e["id"] == port.entity), None)
            x,y = port.belt
            check(entity and entity["name"] == "transport-belt" and
                  entity["position"] == dict(x=x+.5, y=y+.5) and entity["direction"] == direction
                  and (entity["group"] == a.owner if port == a else b.owner in export["owners"]),
                  "Connector dependency mismatch")
            dependencies.append(dict(kind=kind, owner=port.owner, dataset=plan["dataset"],
                                     group=entity["group"], entity=port.entity))
        xs, ys, _ = zip(*route.tiles)
        bounds = [min(xs), min(ys), max(xs)+1, max(ys)+1]
        ax, ay = (bounds[0]+bounds[2])//2, (bounds[1]+bounds[3])//2
        region = dict(number=1, label=label, id=group, boundary=bounds, anchor=[ax,ay],
                      offset=[ax%64,ay%64], entityCount=len(route.tiles))
        plan = dict(format="railway-construction-plan", version=1, release="gfoe-0.3.1",
                    surface=bank["surface"], seed=bank["seed"], dataset=bank["dataset"],
                    scope="network", grid=64, components=[], stationPorts=[], regions=[region],
                    entities=[], wires=[], validation=dict(physical="validated included groups",
                    operational="unverified", warnings=["Requires both external seams and ore service"],
                    exclusions=["Station and smelter infrastructure"]))
        bp = {"item":"blueprint", "version":export["blueprint"]["blueprint"]["version"],
              "label":label, "description":f"Place unrotated at {ax}, {ay}",
              "snap-to-grid":dict(x=64,y=64), "absolute-snapping":True,
              "position-relative-to-grid":dict(x=ax%64,y=ay%64), "entities":[]}
        roles = {i+j: role for i in route.pairs for j,role in enumerate(("input","output"))}
        for i,(x,y,d) in enumerate(route.tiles):
            spec = dict(name="transport-belt", direction=d)
            if i in roles:
                spec.update(name="underground-belt", type=roles[i])
            plan["entities"].append(dict(spec, id=i+1, position=dict(x=x+.5,y=y+.5),
                                         classification="belt", group=group, region=group,
                                         component=None, dependsOn=[]))
            bp["entities"].append(dict(spec, entity_number=i+1,
                                       position=dict(x=x+.5-ax,y=y+.5-ay)))
        raw = json.dumps(dict(blueprint=bp), separators=(",", ":")).encode()
        code = "0" + base64.b64encode(zlib.compress(raw)).decode()
        check(decode(code) == bp, "Blueprint round trip failed")
        groups.append(dict(id=group, label=label, dependencies=dependencies, service=a.service,
                           construction=plan, blueprint_string=code, deployment_authorized=False))
    return groups
