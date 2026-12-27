local path = LockOn_Options.script_path
dofile(path.."config.lua")

devices    = {PROBE = 1, CAMERA = 2}
creators   = {}
indicators = {}

if AIRCRAFT[get_aircraft_type()] then
	creators[devices.PROBE]     = {"avLuaDevice", path.."probe.lua"}
	indicators[#indicators + 1] = {"ccIndicator", path.."panel_init.lua"}
	if OWN_CAMERA then
		-- Same form as the Mi-8's device_init.lua; both classes are compiled in the Mi-8 module.
		creators[devices.CAMERA]    = {"Mi8::avCargo_Camera", path.."cargo_cam.lua", {}, ""}
		indicators[#indicators + 1] = {"Mi8::ccCargo_Camera", path.."camera_init.lua", devices.CAMERA, {{}, {}, RENDER_ID}}
	end
end
