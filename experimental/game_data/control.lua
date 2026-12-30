-- Runs once in a disposable --create world. No player, force or map state.
local function keys(values)
  local names = {}
  for name in pairs(values) do names[#names + 1] = name end
  table.sort(names)
  return names
end

local function categories(recipe)
  if script.active_mods.base:match("^2%.0%.") then
    local result = {recipe.category}
    for _, name in pairs(recipe.additional_categories or {}) do
      result[#result + 1] = name
    end
    return result
  end
  return recipe.categories
end

local function entity(p)
  local kind = p.type
  local row = {}
  if kind == "assembling-machine" or kind == "furnace" or kind == "rocket-silo" then
    row.crafting_speed = p.get_crafting_speed()
    row.crafting_categories = keys(p.crafting_categories)
    if kind ~= "furnace" and p.fixed_recipe then row.fixed_recipe = p.fixed_recipe.name end
  elseif kind == "mining-drill" then
    row.mining_speed = p.mining_speed
    row.resource_categories = keys(p.resource_categories)
    row.resource_drain_rate_percent = p.resource_drain_rate_percent
  elseif kind == "resource" then
    row.resource_category = p.resource_category
    local m = p.mineable_properties
    row.mining = {minable=m.minable, mining_time=m.mining_time, products=m.products,
                  required_fluid=m.required_fluid, fluid_amount=m.fluid_amount}
    row.infinite_resource = p.infinite_resource
    if p.infinite_resource then
      row.minimum_resource_amount = p.minimum_resource_amount
      row.normal_resource_amount = p.normal_resource_amount
      row.infinite_depletion_resource_amount = p.infinite_depletion_resource_amount
    end
  elseif kind == "transport-belt" or kind == "underground-belt" or kind == "splitter" then
    row.belt_speed = p.belt_speed
  elseif kind == "inserter" then
    row.rotation_speed = p.get_inserter_rotation_speed()
    row.extension_speed = p.get_inserter_extension_speed()
    row.stack_size_bonus = p.inserter_stack_size_bonus
    row.pickup_position = p.inserter_pickup_position
    row.drop_position = p.inserter_drop_position
  elseif kind == "cargo-wagon" then
    row.inventory_slots = p.get_inventory_size(defines.inventory.cargo_wagon)
  elseif kind == "fluid-wagon" then
    row.fluid_capacity = p.get_fluid_capacity()
  elseif kind == "locomotive" then
    row.fuel_slots = p.get_inventory_size(defines.inventory.fuel)
  elseif kind == "artillery-wagon" then
    row.ammo_slots = p.get_inventory_size(defines.inventory.artillery_wagon_ammo)
  else
    return nil
  end
  if row.crafting_speed or row.mining_speed then
    row.module_slots = p.module_inventory_size
    row.allowed_effects = p.allowed_effects
    row.allowed_module_categories = p.allowed_module_categories
    row.effect_receiver = p.effect_receiver
  end
  row.type = kind
  row.tile_width = p.tile_width
  row.tile_height = p.tile_height
  row.collision_box = p.collision_box
  row.surface_conditions = p.surface_conditions
  return row
end

script.on_init(function()
  local data = {
    game_version=helpers.game_version, active_mods=script.active_mods,
    items={}, fluids={}, recipes={}, entities={}, technologies={},
    locations={}, surface_properties={}
  }
  for name, p in pairs(prototypes.item) do
    local row = {type=p.type, stack_size=p.stack_size}
    if p.place_result then row.place_result = p.place_result.name end
    if p.type == "module" then
      row.module_effects = p.module_effects
      row.category = p.category
    end
    data.items[name] = row
  end
  for name, p in pairs(prototypes.fluid) do
    data.fluids[name] = {default_temperature=p.default_temperature, max_temperature=p.max_temperature}
  end
  for name, p in pairs(prototypes.recipe) do
    data.recipes[name] = {
      ingredients=p.ingredients, products=p.products, energy=p.energy,
      categories=categories(p), enabled=p.enabled, hidden=p.hidden,
      allowed_effects=p.allowed_effects, allowed_module_categories=p.allowed_module_categories,
      maximum_productivity=p.maximum_productivity, surface_conditions=p.surface_conditions
    }
  end
  for name, p in pairs(prototypes.entity) do data.entities[name] = entity(p) end
  for name, p in pairs(prototypes.technology) do
    local unlocks = {}
    for _, effect in pairs(p.effects or {}) do
      if effect.type == "unlock-recipe" then unlocks[#unlocks + 1] = effect.recipe end
    end
    table.sort(unlocks)
    data.technologies[name] = {prerequisites=keys(p.prerequisites), unlocks=unlocks}
  end
  for name, p in pairs(prototypes.space_location) do
    data.locations[name] = {type=p.type, surface_properties=p.surface_properties}
  end
  for name, p in pairs(prototypes.surface_property) do
    data.surface_properties[name] = p.default_value
  end
  helpers.write_file("prototypes.json", helpers.table_to_json(data), false)
end)
