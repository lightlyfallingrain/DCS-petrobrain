-- The display under test: lower part of the area, linked to the 9K113 device with its own render id.
dofile(LockOn_Options.script_path.."PetrobrainSightTest/draw.lua")
backing(-H * 0.15, -H)

local id = GetRenderTarget and GetRenderTarget() or -1
if id >= 0 then
	quad("render_target_"..string.format("%d", id + 1), -0.4, -H * 0.18, 0.4, -H * 0.97)
end
label("LINKED TO 9K113, render id "..string.format("%d", id), -0.97, -H * 0.18)
