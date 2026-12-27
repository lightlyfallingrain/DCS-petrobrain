-- Petrobrain camera plugin test: DCS World video game add-on, simulated aircraft only. See the README in the repository.
declare_plugin("PetrobrainCameraPlugin",
{
	installed     = true,
	dirName       = current_mod_path,
	displayName   = "Petrobrain camera plugin test",
	shortName     = "PetrobrainCameraPlugin",
	fileMenuName  = "PetrobrainCameraPlugin",
	version       = "0.1",
	state         = "installed",
	developerName = "Petrobrain",
	info          = "Temporary test. Remove with camera_plugin_test.py restore.",
})

-- Same call as the game's NS430/entry.lua. '*' is every aircraft; Cockpit/device_init.lua adds nothing outside AIRCRAFT.
add_plugin_systems('PetrobrainCameraPlugin', '*', current_mod_path..'/Cockpit/', {})

plugin_done()
