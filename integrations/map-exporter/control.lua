-- Map Exporter 0.5.0: read-only terrain, factory and railway snapshot for rail planning.
-- /export_rail_map [radius_chunks] [player|spawn] [existing|generate]
-- /export_map      [radius_chunks] [spawn|player] [generate|existing] (legacy alias)
-- Existing = only already-generated chunks; generate = reveal chunks first.

local CHUNK = 32
local CELL = 8
local MAX_RADIUS = 128
local WATER_TILES = {
  "water", "deepwater", "water-green", "deepwater-green",
  "water-shallow", "water-mud"
}

-- 2.x rails; also recognize modded rail entities whose type ends in "rail".
-- Ramps and supports are infrastructure, not ordinary rail geometry.
local RAIL_TYPES = {
  ["straight-rail"] = true, ["half-diagonal-rail"] = true,
  ["curved-rail-a"] = true, ["curved-rail-b"] = true,
  ["elevated-straight-rail"] = true,
  ["elevated-half-diagonal-rail"] = true,
  ["elevated-curved-rail-a"] = true,
  ["elevated-curved-rail-b"] = true,
}
local SIGNAL_TYPES = { ["rail-signal"] = true, ["rail-chain-signal"] = true }
local TRAIN_TYPES = {
  locomotive = true, ["cargo-wagon"] = true,
  ["fluid-wagon"] = true, ["artillery-wagon"] = true,
}
local EXCLUDED_TYPES = {
  character = true, ["combat-robot"] = true, ["construction-robot"] = true,
  ["logistic-robot"] = true, unit = true,
  ["item-entity"] = true, ["item-request-proxy"] = true,
  corpse = true, explosion = true, fire = true,
  smoke = true, ["smoke-with-trigger"] = true,
  projectile = true, particle = true, fish = true,
  ["deconstructible-tile-proxy"] = true, ["highlight-box"] = true,
}
local function is_rail_type(kind)
  return RAIL_TYPES[kind] or (kind:find("rail", 1, true) ~= nil
    and kind ~= "rail-ramp" and kind ~= "rail-support"
    and kind ~= "rail-signal" and kind ~= "rail-chain-signal"
    and kind:sub(-4) == "rail")
end
local function position(p)
  if not p then return nil end
  return { x = p.x, y = p.y }
end
local function rectangle(b)
  if not b then return nil end
  return { b.left_top.x, b.left_top.y, b.right_bottom.x, b.right_bottom.y }
end
local function generic_entity(e)
  return {
    id = e.unit_number, name = e.name, type = e.type,
    x = e.position.x, y = e.position.y,
    direction = e.direction, force = e.force and e.force.name or nil,
    box = rectangle(e.bounding_box),
  }
end
local function rail_location(loc)
  if not loc then return nil end
  return {
    x = loc.position.x, y = loc.position.y,
    direction = loc.direction, rail_layer = loc.rail_layer,
  }
end

local function add_to_cell(cells, x, y, amount)
  local cx, cy = math.floor(x / CELL) * CELL, math.floor(y / CELL) * CELL
  local key = cx .. "," .. cy
  local c = cells[key]
  if c then c.n = c.n + amount
  else cells[key] = { x = cx, y = cy, n = amount } end
end
local function cells_to_list(cells)
  local result = {}
  for _, c in pairs(cells) do result[#result + 1] = c end
  table.sort(result, function(a, b)
    if a.y == b.y then return a.x < b.x end
    return a.y < b.y
  end)
  return result
end
local function say(player, msg)
  if player then player.print(msg) else game.print(msg); rcon.print(msg) end
end

local function dedupe_add(list, seen, e, record)
  -- Chunk queries return entities whose collision box touches the area, so
  -- large machines and rails can occur in multiple chunks.
  local key
  if e.unit_number then
    key = "id:" .. tostring(e.unit_number)
  else
    key = e.name .. ":" .. tostring(e.position.x) .. ":" ..
      tostring(e.position.y) .. ":" .. tostring(e.direction)
  end
  if seen[key] then return end
  seen[key] = true
  list[#list + 1] = record
end

-- RLE at 1-tile resolution, rather than treating any 8x8 cell with water as
-- wholly impassable. Preserve the water prototype name as well.
local function collect_water(area, surface, water_cells, water_runs)
  local rows = {}
  for _, tile in pairs(surface.find_tiles_filtered({ area = area, name = WATER_TILES })) do
    local x, y = tile.position.x, tile.position.y
    add_to_cell(water_cells, x, y, 1)
    local row = rows[y]
    if not row then row = {}; rows[y] = row end
    row[#row + 1] = { x = x, name = tile.name }
  end
  for y, row in pairs(rows) do
    table.sort(row, function(a, b) return a.x < b.x end)
    local first, last, kind = nil, nil, nil
    for _, t in ipairs(row) do
      if first ~= nil and t.x == last + 1 and t.name == kind then
        last = t.x
      else
        if first ~= nil then
          water_runs[#water_runs + 1] = { x = first, y = y, n = last - first + 1, name = kind }
        end
        first, last, kind = t.x, t.x, t.name
      end
    end
    if first ~= nil then
      water_runs[#water_runs + 1] = { x = first, y = y, n = last - first + 1, name = kind }
    end
  end
end

local function is_rock(e)
  return e.type == "simple-entity" and
    (e.name:find("rock", 1, true) ~= nil or e.name:find("boulder", 1, true) ~= nil)
end

local function collect_train(train, trains, train_seen)
  if not train or train_seen[train.id] then return end
  train_seen[train.id] = true
  local stations = {}
  -- This is the simplified current schedule, not 2.x interrupts / groups.
  local schedule = train.schedule
  if schedule and schedule.records then
    for _, rec in ipairs(schedule.records) do
      if rec.station then stations[#stations + 1] = rec.station end
    end
  end
  local locomotives = train.locomotives
  trains[#trains + 1] = {
    id = train.id, speed = train.speed, manual_mode = train.manual_mode,
    state = train.state,
    locomotives = #(locomotives.front_movers or {}) + #(locomotives.back_movers or {}),
    cargo_wagons = #(train.cargo_wagons or {}),
    fluid_wagons = #(train.fluid_wagons or {}),
    carriages = #(train.carriages or {}),
    schedule_stations = stations,
  }
end

local function collect_entity(e, result, seen, train_seen)
  if not e.valid then return end
  local kind = e.type
  if kind == "resource" then
    dedupe_add(result.resources, seen.resources, e,
      { name = e.name, x = e.position.x, y = e.position.y, amount = e.amount })
  elseif kind == "cliff" then
    local c = generic_entity(e)
    c.cliff_orientation = e.cliff_orientation
    dedupe_add(result.cliffs, seen.cliffs, e, c)
  elseif kind == "unit-spawner" then
    dedupe_add(result.enemy_spawners, seen.enemy_spawners, e,
      { name = e.name, x = e.position.x, y = e.position.y })
  elseif kind == "tree" then
    -- Trees are counted by cell; take care not to double count edge touches.
    local key = e.unit_number or
      (e.name .. ":" .. e.position.x .. ":" .. e.position.y)
    if not seen.trees[key] then
      seen.trees[key] = true
      add_to_cell(result.tree_cells, e.position.x, e.position.y, 1)
    end
  elseif is_rock(e) then
    dedupe_add(result.rocks, seen.rocks, e, generic_entity(e))
  elseif kind == "entity-ghost" then
    local ghost = generic_entity(e)
    ghost.ghost_name, ghost.ghost_type = e.ghost_name, e.ghost_type
    dedupe_add(result.entity_ghosts, seen.entity_ghosts, e, ghost)
  elseif is_rail_type(kind) then
    local rail = generic_entity(e)
    rail.orientation = e.orientation
    rail.secondary_box = rectangle(e.secondary_bounding_box)
    rail.ends = {}
    -- Exact rail-end and signal anchor locations in native game coordinates.
    for _, end_name in ipairs({ "front", "back" }) do
      local ok, rail_end = pcall(e.get_rail_end, defines.rail_direction[end_name])
      if ok and rail_end then
        rail.ends[end_name] = {
          location = rail_location(rail_end.location),
          in_signal = rail_location(rail_end.in_signal_location),
          out_signal = rail_location(rail_end.out_signal_location),
        }
      end
    end
    dedupe_add(result.rails, seen.rails, e, rail)
  elseif kind == "rail-ramp" or kind == "rail-support" then
    dedupe_add(result.rail_supports, seen.rail_supports, e, generic_entity(e))
  elseif SIGNAL_TYPES[kind] then
    local signal = generic_entity(e)
    signal.rail_layer = e.rail_layer
    signal.connected_rail_ids = {}
    for _, rail in pairs(e.get_connected_rails()) do
      signal.connected_rail_ids[#signal.connected_rail_ids + 1] = rail.unit_number
    end
    dedupe_add(result.rail_signals, seen.rail_signals, e, signal)
  elseif kind == "train-stop" then
    local stop = generic_entity(e)
    stop.station_name = e.backer_name
    stop.connected_rail_id = e.connected_rail and e.connected_rail.unit_number or nil
    stop.connected_rail_direction = e.connected_rail_direction
    stop.trains_limit = e.trains_limit
    dedupe_add(result.train_stops, seen.train_stops, e, stop)
  elseif TRAIN_TYPES[kind] then
    local stock = generic_entity(e)
    stock.orientation = e.orientation
    stock.train_id = e.train and e.train.id or nil
    dedupe_add(result.rolling_stock, seen.rolling_stock, e, stock)
    collect_train(e.train, result.trains, train_seen)
  elseif e.is_entity_with_owner and not EXCLUDED_TYPES[kind] then
    -- Buildings, belts, mining drills, furnaces, inserters, pipes, walls,
    -- power poles, vehicles etc. Exact collision boxes are critical for routing.
    dedupe_add(result.structures, seen.structures, e, generic_entity(e))
  end
end

local function parse_request(event, legacy)
  local player = event.player_index and game.get_player(event.player_index) or nil
  local args = {}
  for token in (event.parameter or ""):gmatch("%S+") do
    args[#args + 1] = string.lower(token)
  end
  local radius = legacy and 12 or 64
  local center_mode = legacy and "spawn" or "player"
  local scan_mode = "existing"
  local index = 1
  local all_generated = args[1] == "all"
  if all_generated then index = 2 end
  if args[1] and tonumber(args[1]) then
    radius = math.floor(tonumber(args[1]))
    index = 2
  end
  for i = index, #args do
    local value = args[i]
    if value == "spawn" or value == "player" then center_mode = value
    elseif value == "existing" or value == "generate" then scan_mode = value
    else
      say(player, "Map Exporter: unknown option '" .. value ..
        "'. Use /export_rail_map [radius] [player|spawn] [existing|generate].")
      return nil
    end
  end
  if all_generated and scan_mode == "generate" then
    say(player, "Map Exporter: all mode only supports existing chunks."); return nil
  end
  if radius < 2 or radius > MAX_RADIUS then
    say(player, "Map Exporter: radius must be between 2 and " .. MAX_RADIUS .. " chunks.")
    return nil
  end
  if center_mode == "player" and not player then
    say(player, "Map Exporter: 'player' center requires running the command as a player.")
    return nil
  end
  return { player = player, radius = radius, center_mode = center_mode,
    scan_mode = scan_mode, legacy = legacy, all_generated = all_generated }
end

local function begin_scan(opts)
  local player = opts.player
  local surface = game.surfaces["nauvis"]
  if not surface then say(player, "Map Exporter: Nauvis surface not found."); return end
  local force = (player and player.force) or game.forces["player"]
  local spawn = force.get_spawn_position(surface)
  if opts.center_mode == "player" and player.surface ~= surface then
    say(player, "Map Exporter: move your character to Nauvis, or use the 'spawn' center option.")
    return
  end
  local center = opts.center or (opts.center_mode == "player") and player.position or spawn
  local cx0, cy0 = math.floor(center.x / CHUNK), math.floor(center.y / CHUNK)
  local radius = opts.radius
  local minx,miny,maxx,maxy = cx0-radius,cy0-radius,cx0+radius,cy0+radius
  local chunks = {}
  if opts.all_generated then
    minx,miny,maxx,maxy = math.huge,math.huge,-math.huge,-math.huge
    for c in surface.get_chunks() do
      if surface.is_chunk_generated(c) then
        chunks[#chunks+1]={x=c.x,y=c.y}
        minx,miny,maxx,maxy=math.min(minx,c.x),math.min(miny,c.y),math.max(maxx,c.x),math.max(maxy,c.y)
      end
    end
    if #chunks==0 then say(player,"No generated chunks."); return end
  end

  if not opts.gui and opts.scan_mode == "generate" then
    say(player, "Map Exporter: generating terrain; the game may pause on large scans.")
    surface.request_to_generate_chunks(center, radius)
    surface.force_generate_chunk_requests()
  elseif not opts.gui then
    say(player, "Map Exporter: scanning already-generated chunks (unexplored space stays unknown)...")
  end

  storage.regional_sequence = (storage.regional_sequence or 0)+1
  local id = string.format("nauvis-%s-t%d-%d", tostring(surface.map_gen_settings.seed),game.tick,storage.regional_sequence)
  if opts.gui then
    storage.random = storage.random or game.create_random_generator()
    id = id .. "-" .. storage.random(1, 2147483647)
  end
  local result = {
    dataset_id=id, tick=game.tick, extent_mode=opts.all_generated and "all" or "radius",
    format_version = 2, exporter_version = "0.5.0", surface = surface.name,
    seed = surface.map_gen_settings.seed, spawn = position(spawn),
    center = position(center), center_mode = opts.center_mode,
    scan_mode = opts.scan_mode, radius_chunks = radius, cell_size = CELL,
    chunks_scanned = 0, chunks_missing = 0, generated_chunks = {},
    bounds = {
      left_top = { x = minx * CHUNK, y = miny * CHUNK },
      right_bottom = { x = (maxx+1) * CHUNK, y = (maxy+1) * CHUNK },
    },
    map_gen_settings = surface.map_gen_settings,
    resources = {}, cliffs = {}, enemy_spawners = {}, rocks = {},
    water_cells = {}, tree_cells = {}, water_runs = {},
    rails = {}, rail_supports = {}, rail_signals = {}, train_stops = {},
    rolling_stock = {}, trains = {}, structures = {}, entity_ghosts = {},
  }
  local seen = { trees = {} }
  for _, key in ipairs({"resources", "cliffs", "enemy_spawners", "rocks", "rails",
    "rail_supports", "rail_signals", "train_stops", "rolling_stock",
    "structures", "entity_ghosts"}) do seen[key] = {} end
  local width = maxx - minx + 1
  return {surface=surface, result=result, seen=seen, trains_seen={}, chunks=chunks,
    minx=minx, miny=miny, width=width, total=opts.all_generated and #chunks or width*(maxy-miny+1),
    cursor=0, player=player, gui=opts.gui, atlas=opts.atlas}
end

local function scan_batch(job, limit)
  local surface, result, seen, trains_seen = job.surface, job.result, job.seen, job.trains_seen
  local last = math.min(job.total, job.cursor + limit)
  for i=job.cursor,last-1 do
      local chunk = job.chunks[i+1]
      local cx = chunk and chunk.x or job.minx + math.floor(i / job.width)
      local cy = chunk and chunk.y or job.miny + i % job.width
      if job.gui and result.scan_mode == "generate" and not surface.is_chunk_generated({cx,cy}) then
        surface.request_to_generate_chunks({cx*CHUNK+16,cy*CHUNK+16}, 0)
        surface.force_generate_chunk_requests()
      end
      if surface.is_chunk_generated({ cx, cy }) then
        result.chunks_scanned = result.chunks_scanned + 1
        result.generated_chunks[#result.generated_chunks + 1] = { x = cx, y = cy }
        local area = {
          { cx * CHUNK, cy * CHUNK },
          { (cx + 1) * CHUNK, (cy + 1) * CHUNK },
        }
        for _, e in pairs(surface.find_entities_filtered({ area = area })) do
          collect_entity(e, result, seen, trains_seen)
        end
        collect_water(area, surface, result.water_cells, result.water_runs)
      else
        result.chunks_missing = result.chunks_missing + 1
      end
  end
  job.cursor = last
end

local function finish_scan(job)
  local result, player = job.result, job.player
  local id, b = result.dataset_id, result.bounds
  local area = (b.right_bottom.x-b.left_top.x)*(b.right_bottom.y-b.left_top.y)
  result.chunks_missing = area / (CHUNK*CHUNK) - result.chunks_scanned
  result.water_cells = cells_to_list(result.water_cells)
  result.tree_cells = cells_to_list(result.tree_cells)
  table.sort(result.water_runs, function(a, b)
    if a.y == b.y then return a.x < b.x end
    return a.y < b.y
  end)
  local filename = "regional-export/" .. id .. "/map.json"
  helpers.write_file(filename, helpers.table_to_json(result), false, player and player.index or nil)
  storage.latest_region = {id=id,bounds=result.bounds,seed=result.seed,surface=result.surface,tick=result.tick}
  say(player, string.format(
    "Map Exporter: script-output/%s | chunks %d/%d, ores %d, rails %d, signals %d, stations %d, structures %d, water runs %d.",
    filename, result.chunks_scanned,
    result.chunks_scanned + result.chunks_missing, #result.resources,
    #result.rails, #result.rail_signals, #result.train_stops,
    #result.structures, #result.water_runs
  ))
end

local function export_map(opts)
  if storage.job then say(opts.player, "Map Exporter: export already running."); return end
  local job = begin_scan(opts)
  if job then
    scan_batch(job, job.total)
    finish_scan(job)
  end
end

commands.add_command("export_rail_map",
  "Export terrain, rail and factory snapshot: /export_rail_map [radius] [player|spawn] [existing|generate]",
  function(event)
    local opts = parse_request(event, false)
    if opts then export_map(opts) end
  end)
commands.add_command("export_map",
  "Legacy map command, now with rails: /export_map [radius] [spawn|player] [generate|existing]",
  function(event)
    local opts = parse_request(event, true)
    if opts then export_map(opts) end
  end)


-- Native screenshot capture. No console /c required and no world entities modified.
-- /capture_factory [zoom] [width_px] [height_px]
-- /capture_factory_at <x> <y> [zoom] [width_px] [height_px]
-- /capture_factory_atlas [grid_size] [zoom] [width_px] [height_px]
-- Zoom is Factorio's screenshot zoom, not tiles-per-pixel.
local function screenshot_player(event)
  if not event.player_index then
    game.print("Map Exporter: screenshot commands must be run by a player in-game.")
    return nil
  end
  local player = game.get_player(event.player_index)
  if not player or not player.valid then return nil end
  if player.surface.name ~= "nauvis" then
    player.print("Map Exporter: stand on Nauvis to capture this factory.")
    return nil
  end
  return player
end

local function parse_screenshot_dimensions(zoom_text, width_text, height_text, player)
  local zoom = zoom_text and tonumber(zoom_text) or (not zoom_text and 0.5)
  local width = width_text and tonumber(width_text) or (not width_text and 2048)
  local height = height_text and tonumber(height_text) or (not height_text and 2048)
  if not zoom or zoom < 0.05 or zoom > 4 then
    player.print("Map Exporter: zoom must be between 0.05 and 4.")
    return nil
  end
  if not width or not height or width < 512 or width > 4096 or width % 1 ~= 0 or height < 512 or height > 4096 or height % 1 ~= 0 then
    player.print("Map Exporter: width and height must be whole pixels between 512 and 4096.")
    return nil
  end
  return zoom, width, height
end

local function screenshot_at(player, center, zoom, width, height, filename)
  -- All paths are relative and confined to Factorio's screenshot output location.
  game.take_screenshot({
    player = player,
    surface = player.surface,
    position = center,
    resolution = { x = width, y = height },
    zoom = zoom,
    path = filename,
    show_gui = false,
    daytime = 0.0,
    hide_clouds = true,
    hide_fog = true,
    water_tick = game.tick,
    show_entity_info = false,
  })
end

local function args_of(parameter)
  local args = {}
  for value in string.gmatch(parameter or "", "%S+") do
    args[#args + 1] = value
  end
  return args
end

commands.add_command("capture_factory",
  "Capture a Factorio-rendered image: /capture_factory [zoom] [width_px] [height_px]",
  function(event)
    local player = screenshot_player(event)
    if not player then return end
    local a = args_of(event.parameter)
    local zoom, width, height = parse_screenshot_dimensions(a[1], a[2], a[3], player)
    if not zoom then return end
    local filename = "factory-snapshot-" .. tostring(player.surface.map_gen_settings.seed) .. ".png"
    screenshot_at(player, player.position, zoom, width, height, filename)
    player.print("Map Exporter: screenshot requested: " .. filename .. " (check Factorio's screenshots output).")
  end)

commands.add_command("capture_factory_at",
  "Capture a map coordinate: /capture_factory_at <x> <y> [zoom] [width_px] [height_px]",
  function(event)
    local player = screenshot_player(event)
    if not player then return end
    local a = args_of(event.parameter)
    local x, y = tonumber(a[1]), tonumber(a[2])
    if not x or not y then
      player.print("Usage: /capture_factory_at <x> <y> [zoom] [width_px] [height_px]")
      return
    end
    local zoom, width, height = parse_screenshot_dimensions(a[3], a[4], a[5], player)
    if not zoom then return end
    local filename = string.format("factory-at-%d-%d.png", math.floor(x), math.floor(y))
    screenshot_at(player, { x = x, y = y }, zoom, width, height, filename)
    player.print("Map Exporter: screenshot requested: " .. filename)
  end)

-- Each request has a persistent sequence plus tick/player/seed identity.
-- Optional explicit center avoids dependence on character position.
commands.add_command("capture_factory_atlas",
  "Capture georeferenced atlas: /capture_factory_atlas [grid] [zoom] [width] [height] [x y]",
  function(event)
    local player = screenshot_player(event)
    if not player then return end
    local a = args_of(event.parameter)
    local n = a[1] and tonumber(a[1]) or (not a[1] and 3)
    if not n or n % 1 ~= 0 or n < 1 or n > 5 then
      player.print("Map Exporter: atlas grid size must be 1 to 5.")
      return
    end
    local zoom, width, height = parse_screenshot_dimensions(a[2], a[3], a[4], player)
    if not zoom then return end
    local cx, cy = player.position.x, player.position.y
    if a[5] or a[6] then
      cx, cy = tonumber(a[5]), tonumber(a[6])
      if not cx or not cy then
        player.print("Map Exporter: supply both center coordinates x y.")
        return
      end
    end
    if #a > 6 then player.print("Map Exporter: too many arguments."); return end
    local ppm = 32 * zoom
    -- Integer pixel stride avoids fractional-pixel overlap during stitching.
    local stride_x = math.floor(width * 0.85 + 0.5)
    local stride_y = math.floor(height * 0.85 + 0.5)
    local step_x, step_y = stride_x / ppm, stride_y / ppm
    local total_w, total_h = width + (n-1)*stride_x, height + (n-1)*stride_y
    local seed = player.surface.map_gen_settings.seed
    storage.atlas_sequence = (storage.atlas_sequence or 0) + 1
    local id = string.format("nauvis-%s-t%d-p%d-%d", tostring(seed), game.tick, player.index, storage.atlas_sequence)
    local dir = "factory-atlas/" .. id .. "/"
    local function bounds(x,y,w,h)
      return {left_top={x=x-w/2,y=y-h/2},right_bottom={x=x+w/2,y=y+h/2}}
    end
    local manifest = {
      format = "factorio-atlas-v1", exporter_version = "0.5.0",
      capture_id = id, surface = player.surface.name, seed = seed,
      tick = game.tick, center = {x=cx,y=cy}, grid = {rows=n,columns=n},
      zoom = zoom, pixels_per_tile = ppm, daytime = 0.0,
      resolution = {width=width,height=height},
      stride_pixels = {x=stride_x,y=stride_y},
      overlap_pixels = {x=width-stride_x,y=height-stride_y},
      mosaic_resolution = {width=total_w,height=total_h},
      bounds = bounds(cx,cy,total_w/ppm,total_h/ppm),
      geometry_status = "nominal; verify against known world anchors",
      tiles = {},
    }
    for row = 1, n do
      for col = 1, n do
        local x = cx + (col - (n + 1) / 2) * step_x
        local y = cy + (row - (n + 1) / 2) * step_y
        local filename = string.format("%s-r%d-c%d.png", id, row, col)
        screenshot_at(player, {x=x,y=y}, zoom, width, height, dir .. filename)
        manifest.tiles[#manifest.tiles+1] = {
          filename=filename,row=row,column=col,center={x=x,y=y},
          bounds=bounds(x,y,width/ppm,height/ppm),
          pixel_offset={x=(col-1)*stride_x,y=(row-1)*stride_y},
        }
      end
    end
    -- This records requests, not confirmation that the PNGs finished writing.
    helpers.write_file(dir .. "atlas-manifest.json", helpers.table_to_json(manifest), false, player.index)
    player.print(string.format("Map Exporter: requested %d images. Upload complete folder script-output/%s after all PNGs appear.",n*n,dir))
  end)

-- Regional imagery is opt-in, one resolution per request, with a hard batch cap.
local function capture_region(player, parameter)
  local region=storage.latest_region
  if not region or region.seed~=player.surface.map_gen_settings.seed then player.print("Export a regional map first."); return end
  local a=args_of(parameter)
  local zoom,w,h=parse_screenshot_dimensions(a[1] or "0.0625",a[2] or "2048",a[2] or "2048",player)
  if not zoom then return end
  local mode=a[3] or "preview"
  if #a>3 or (mode~="preview" and mode~="capture") then player.print("Use /capture_region [zoom] [resolution] [preview|capture]"); return end
  local ppm=32*zoom
  local stride=math.floor(w*0.85+0.5)
  local b=region.bounds
  local nx=math.max(1,math.ceil(((b.right_bottom.x-b.left_top.x)*ppm-w)/stride)+1)
  local ny=math.max(1,math.ceil(((b.right_bottom.y-b.left_top.y)*ppm-h)/stride)+1)
  player.print(string.format("Regional atlas: %d x %d = %d images; %.1f MiB raw RGBA (PNG size varies).",nx,ny,nx*ny,nx*ny*w*h*4/1048576))
  if mode=="preview" then return end
  if nx*ny>64 then player.print("Capture exceeds 64-image safety cap; reduce zoom or increase resolution."); return end
  storage.atlas_sequence=(storage.atlas_sequence or 0)+1
  local id=region.id.."-atlas-t"..game.tick.."-"..storage.atlas_sequence
  local dir="regional-export/"..region.id.."/"..id.."/"
  local left=(b.left_top.x+b.right_bottom.x-(w+(nx-1)*stride)/ppm)/2
  local top=(b.left_top.y+b.right_bottom.y-(h+(ny-1)*stride)/ppm)/2
  local function bounds(x,y,ww,hh) return {left_top={x=x,y=y},right_bottom={x=x+ww,y=y+hh}} end
  local m={format="factorio-atlas-v1",exporter_version="0.5.0",dataset_id=region.id,capture_id=id,seed=region.seed,surface=region.surface,tick=game.tick,map_tick=region.tick,zoom=zoom,pixels_per_tile=ppm,daytime=0,grid={rows=ny,columns=nx},resolution={width=w,height=h},stride_pixels={x=stride,y=stride},overlap_pixels={x=w-stride,y=h-stride},mosaic_resolution={width=w+(nx-1)*stride,height=h+(ny-1)*stride},bounds=bounds(left,top,(w+(nx-1)*stride)/ppm,(h+(ny-1)*stride)/ppm),target_bounds=b,tiles={}}
  m.center={x=(b.left_top.x+b.right_bottom.x)/2,y=(b.left_top.y+b.right_bottom.y)/2}
  for r=1,ny do for c=1,nx do
    local x,y=left+(c-1)*stride/ppm,top+(r-1)*stride/ppm
    local center={x=x+w/ppm/2,y=y+h/ppm/2}
    local filename=string.format("r%d-c%d.png",r,c)
    screenshot_at(player,center,zoom,w,h,dir..filename)
    m.tiles[#m.tiles+1]={filename=filename,row=r,column=c,center=center,bounds=bounds(x,y,w/ppm,h/ppm),pixel_offset={x=(c-1)*stride,y=(r-1)*stride}}
  end end
  helpers.write_file(dir.."atlas-manifest.json",helpers.table_to_json(m),false,player.index)
  player.print("Requested screenshots in script-output/"..dir.."; wait for all PNGs.")
end

commands.add_command("capture_region", " /capture_region [zoom] [resolution] [preview|capture]", function(event)
  local player = screenshot_player(event)
  if player then capture_region(player, event.parameter) end
end)

local presets = {16, 32, 64, 128}
local modes = {"player", "spawn", "custom"}

local function request(player, settings)
  local radius = tonumber(settings.radius)
  if not radius or radius % 1 ~= 0 or radius < 2 or radius > MAX_RADIUS then
    return nil, "Enter a whole radius from 2 to 128."
  end
  if player.surface.name ~= "nauvis" then return nil, "Move to Nauvis to export." end
  local mode = modes[settings.mode]
  if not mode then return nil, "Choose a center." end
  local center = player.position
  if mode == "spawn" then center = player.force.get_spawn_position(player.surface) end
  if mode == "custom" then
    local x, y = tonumber(settings.x), tonumber(settings.y)
    if not x or not y or not (math.abs(x) < 1000000 and math.abs(y) < 1000000) then
      return nil, "Enter valid world coordinates."
    end
    center = {x=x, y=y}
  end
  local side = radius*2+1
  if settings.atlas and side > 222 then return nil, "Atlas exceeds 64 images. Use radius 110 or less." end
  return {player=player, radius=radius, center_mode=mode, center=center, gui=true,
    scan_mode=settings.generate and "generate" or "existing", atlas=settings.atlas}
end

local function refresh(player)
  local frame = player.gui.screen.map_exporter
  if not frame then return end
  local form = frame.form
  local settings = {radius=form.radius.text, mode=form.center.selected_index,
    x=form.coords.x.text, y=form.coords.y.text, generate=form.generate.state, atlas=form.atlas.state}
  form.coords.visible = settings.mode == 3
  form.confirm.visible = settings.generate
  local opts, error_message = request(player, settings)
  local job = storage.job
  form.actions.start.enabled = not job and opts ~= nil and (not settings.generate or form.confirm.state)
  form.actions.cancel.enabled = job ~= nil and job.player == player
  form.progress.visible = job ~= nil
  if job then
    form.progress.value = job.cursor / job.total
    form.status.caption = string.format("Scanning %d / %d chunks",job.cursor,job.total)
  else
    form.status.caption = error_message or (storage.messages or {})[player.index] or ""
  end
  local side = opts and (opts.radius*2+1)
  form.size.caption = side and string.format("%d × %d tiles · %d chunks",side*32,side*32,side*side) or ""
  return opts, settings
end

local function open(player)
  local screen = player.gui.screen
  if screen.map_exporter then screen.map_exporter.destroy(); return end
  local saved = (storage.settings or {})[player.index] or {mode=1,radius="16",x="0",y="0"}
  local frame = screen.add{type="frame",name="map_exporter",caption="Map Exporter",direction="vertical"}
  frame.auto_center = true
  local form = frame.add{type="flow",name="form",direction="vertical"}
  form.add{type="label",name="surface_info",caption=player.surface.name.." · Seed "..tostring(player.surface.map_gen_settings.seed)}
  form.add{type="drop-down",name="center",items={"Player position","Spawn position","Custom coordinates"},selected_index=saved.mode}
  local coords = form.add{type="flow",name="coords",direction="horizontal"}
  for _,axis in ipairs({"x","y"}) do
    coords.add{type="label",caption=axis:upper()}
    coords.add{type="textfield",name=axis,text=saved[axis]}.style.width = 110
  end
  form.add{type="label",caption="Radius in chunks"}
  local buttons = form.add{type="flow",direction="horizontal"}
  for _,radius in ipairs(presets) do
    buttons.add{type="button",name="radius_"..radius,caption=tostring(radius)}
  end
  form.add{type="textfield",name="radius",text=saved.radius}.style.width = 100
  form.add{type="label",name="size"}
  form.add{type="checkbox",name="generate",caption="Generate missing chunks (off = existing only)",state=saved.generate or false}
  form.add{type="checkbox",name="confirm",caption="Confirm terrain generation for this export",state=false}
  form.add{type="checkbox",name="atlas",caption="Screenshot atlas (up to 64 images)",state=saved.atlas or false}
  form.add{type="label",caption="script-output/regional-export/<id>/map.json"}
  form.add{type="progressbar",name="progress"}.style.width = 320
  local status = form.add{type="label",name="status"}
  status.style.single_line = false
  status.style.maximal_width = 360
  local actions = form.add{type="flow",name="actions",direction="horizontal"}
  actions.add{type="button",name="start",caption="Export",style="confirm_button"}
  actions.add{type="button",name="cancel",caption="Cancel export"}
  actions.add{type="button",name="close",caption="Close"}
  player.opened = frame
  refresh(player)
end

script.on_event(defines.events.on_player_changed_surface,function(event)
  local player = game.get_player(event.player_index)
  local frame = player.gui.screen.map_exporter
  if frame then
    frame.form.surface_info.caption = player.surface.name.." · Seed "..tostring(player.surface.map_gen_settings.seed)
    frame.form.confirm.state = false
    refresh(player)
  end
end)

local function toolbar(player)
  if not player.gui.top.map_exporter_button then
    player.gui.top.add{type="button",name="map_exporter_button",caption="Export map"}
  end
end

local function setup()
  for _,player in pairs(game.players) do toolbar(player) end
end
script.on_init(setup)
script.on_configuration_changed(setup)
script.on_event(defines.events.on_player_created,function(event) toolbar(game.get_player(event.player_index)) end)

local function report(player,message)
  storage.messages = storage.messages or {}
  storage.messages[player.index] = message
  player.print("Map Exporter: "..message)
end

local function handle(event)
  local element = event.element
  if not element or not element.valid then return end
  local player = game.get_player(event.player_index)
  if element.get_mod() ~= script.mod_name then return end
  local name = element.name
  if element == player.gui.top.map_exporter_button then open(player); return end
  local frame = player.gui.screen.map_exporter
  if not frame then return end
  local parent = element
  while parent and parent ~= frame do parent = parent.parent end
  if not parent then return end
  if name == "close" or event.name == defines.events.on_gui_closed then frame.destroy(); return end
  local form = frame.form
  local radius = name:match("^radius_(%d+)$")
  if radius then form.radius.text = radius end
  if name == "cancel" and storage.job and storage.job.player == player then
    storage.job = nil
    report(player,"Export cancelled.")
  elseif name == "start" and not storage.job then
    local opts, settings = refresh(player)
    if opts and form.actions.start.enabled then
      form.confirm.state = false
      storage.settings = storage.settings or {}
      storage.settings[player.index] = settings
      local ok, job = pcall(begin_scan,opts)
      if ok then storage.job = job else report(player,tostring(job)) end
    end
  elseif name ~= "confirm" then
    form.confirm.state = false
  end
  refresh(player)
end

script.on_event({defines.events.on_gui_click, defines.events.on_gui_closed,
  defines.events.on_gui_text_changed, defines.events.on_gui_checked_state_changed,
  defines.events.on_gui_selection_state_changed},handle)

local function advance(job)
  scan_batch(job,job.result.scan_mode == "generate" and 1 or 16)
  if job.cursor < job.total then return end
  finish_scan(job)
  storage.job = nil
  report(job.player,"Saved "..job.result.dataset_id.."/map.json")
  if job.atlas then
    if job.player.surface ~= job.surface then error("Map saved. Return to Nauvis to capture the atlas.") end
    capture_region(job.player,"0.0625 2048 capture")
  end
end

local function tick()
  local job = storage.job
  if not job then return end
  if not job.player.valid or not job.surface.valid then storage.job = nil; return end
  local ok, err = pcall(advance,job)
  if not ok then
    storage.job = nil
    report(job.player,"Export error: "..tostring(err))
  end
  refresh(job.player)
end
script.on_event(defines.events.on_tick,tick)
