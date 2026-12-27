-- Display linked to the 9K113 sight device. Modelled on the game's Mi-8MTV2 CARGO_CAM/CARGO_CAM_init.lua.
dofile(LockOn_Options.common_script_path.."devices_defs.lua")
dofile(LockOn_Options.common_script_path.."ViewportHandling.lua")

purposes       = {render_purpose.GENERAL, render_purpose.HUD_ONLY_VIEW}
indicator_type = indicator_types.COMMON
page_subsets   = {LockOn_Options.script_path.."PetrobrainSightTest/sight_page.lua"}
pages          = {{1}}
init_pageID    = 1

update_screenspace_diplacement(4/3, true)
dedicated_viewport_arcade = dedicated_viewport
