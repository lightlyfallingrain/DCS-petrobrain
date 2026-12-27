-- Reports to dcs.log that the plugin's devices run, and which functions the camera device offers to Lua.
-- Then tries to switch the camera on.
dofile(LockOn_Options.script_path.."config.lua")
need_to_be_closed = false
make_default_activity(1.0)

local function report(text)
	if log and log.write then
		log.write("PetrobrainCameraPlugin", log.INFO, text)
	end
end

local ticks = 0

-- Switch-on attempts, sent only to the plugin's own camera. The first two are the game's sensor on/off commands
-- (command_defs.lua: radar 86, electro-optical 87); the rest are the first ten generic cockpit buttons.
local FIRST_TRY, SECONDS_PER_TRY = 32, 5
local TRIES = {87, 86}
for button = 1, 10 do
	TRIES[#TRIES + 1] = 3000 + button
end

local function try_command(number)
	local command = TRIES[number]
	report(string.format("try %d of %d: command %d", number, #TRIES, command))
	if print_message_to_user then
		print_message_to_user(string.format("CAMERA TRY %d of %d", number, #TRIES), SECONDS_PER_TRY)
	end
	GetDevice(2):SetCommand(command, 1)
end

local function describe_camera()
	local camera = GetDevice(2)
	report("camera device: "..tostring(camera))
	local meta  = camera and getmetatable(camera)
	local index = type(meta) == "table" and meta.__index or camera
	if type(index) == "table" then
		local names = {}
		for name in pairs(index) do
			names[#names + 1] = tostring(name)
		end
		table.sort(names)
		report("camera functions: "..table.concat(names, " "))
	end
end

function post_initialize()
	report("probe device started, own camera "..tostring(OWN_CAMERA))
end

function update()
	ticks = ticks + 1
	if ticks == 5 then
		report("probe device running")
		if OWN_CAMERA then
			local ok, err = pcall(describe_camera)
			if not ok then
				report("camera check failed: "..tostring(err))
			end
		end
	end
	local since = ticks - FIRST_TRY
	if OWN_CAMERA and since >= 0 and since % SECONDS_PER_TRY == 0 and TRIES[since / SECONDS_PER_TRY + 1] then
		local ok, err = pcall(try_command, since / SECONDS_PER_TRY + 1)
		if not ok then
			report("try failed: "..tostring(err))
		end
	end
end

function SetCommand() end
