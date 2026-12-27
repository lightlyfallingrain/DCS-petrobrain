-- Petrobrain camera test for the DCS World Mi-24P (video game add-on). See ../README.md.
-- Modelled on the game's own Mi-8MTV2 GunCamera/init.lua.
dofile(LockOn_Options.common_script_path.."devices_defs.lua")
dofile(LockOn_Options.common_script_path.."ViewportHandling.lua")
dofile(LockOn_Options.script_path.."PetrobrainCameraTest/config.lua")

render_target    = RENDER_TARGET
used_render_mask = LockOn_Options.script_path.."PetrobrainCameraTest/gunCameraNoise.bmp"
indicator_type   = indicator_types.COMMON
page_subsets     = {LockOn_Options.script_path.."PetrobrainCameraTest/page.lua"}
pages            = {{1}}
init_pageID      = 1

local settings =
{
	pos       = CAMERA_POS,
	elevation = math.rad(CAMERA_ELEVATION_DEG),
	fov       = math.rad(CAMERA_FOV_DEG),
}

camera = settings

if AIM_TEST then
	-- Every read of `elevation` returns a new value, so the picture nods only if DCS re-reads it in flight.
	local reads = 0
	camera = setmetatable({}, {__index = function(_, key)
		if key ~= "elevation" then
			return settings[key]
		end
		reads = reads + 1
		return settings.elevation + math.rad(10) * math.sin(reads * 0.02)
	end})
end

update_screenspace_diplacement(36/24, false, 0)
dedicated_viewport_arcade = dedicated_viewport

-- The Mi-24P has no gun camera option, so the Mi-8's is used (Options > Special > Mi-8MTV2 > Gun Camera).
options_source        = "Mi-8MTV2"
shots_per_second      = 24
film_moving_animation = {frames_per_turn = 24}
