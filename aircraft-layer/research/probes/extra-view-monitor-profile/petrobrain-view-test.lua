-- Petrobrain extra-view test: a DCS World monitor profile (video game add-on). See README.md in the repository.
_ = function(p) return p end
name = _('Petrobrain view test')
Description = 'Main view plus three small test views on the left'

local COLUMN = screen.width * 0.2
local ROW    = screen.height / 3
local NARROW = math.rad(10)
local LEFT   = -2 -- metres; the game's Stereo.lua uses a negative eye_shift for the left eye

local function test_view(row)
	return
	{
		x = 0,
		y = ROW * row,
		width = COLUMN,
		height = ROW,
		aspect = COLUMN / ROW,
		viewDx = 0,
		viewDy = 0,
		useAbsoluteFOV = true,
		FOV = NARROW,
		useAbsoluteAnglesShift = true,
	}
end

-- Round 3: Main switches the absolute settings off explicitly; the small views differ as follows
-- 1, top: fixed position, 2 m to the side of the pilot, straight ahead
local fixed = test_view(0)
fixed.eye_shift = LEFT
fixed.useAbsoluteCockpitPositioning = true

-- 2, middle: the same, turned by +30 degrees (-30 appeared to turn right in round 1)
local fixed_turned = test_view(1)
fixed_turned.eye_shift = LEFT
fixed_turned.useAbsoluteCockpitPositioning = true
fixed_turned.viewDx = math.rad(30)

-- 3, bottom: control from the pilot's eye without the fixed position; it followed the head in round 1
local head_control = test_view(2)
head_control.useAbsoluteCockpitPositioning = false

Viewports =
{
	Main =
	{
		x = COLUMN,
		y = 0,
		width = screen.width - COLUMN,
		height = screen.height,
		viewDx = 0,
		viewDy = 0,
		aspect = (screen.width - COLUMN) / screen.height,
		useAbsoluteFOV = false,
		useAbsoluteAnglesShift = false,
		useAbsoluteCockpitPositioning = false,
	},
	PetrobrainFixed       = fixed,
	PetrobrainFixedTurned = fixed_turned,
	PetrobrainHeadControl = head_control,
}

UIMainView       = Viewports.Main
GU_MAIN_VIEWPORT = Viewports.Main
