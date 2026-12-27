-- Upper part of the area, one box per render target.
dofile(LockOn_Options.script_path.."draw.lua")
backing(H, -H * 0.1)

local W, T = 0.48, H * 0.9
for i = 1, 4 do
	local left = -0.99 + (i - 1) * 0.5
	quad("render_target_"..i, left, T, left + W, T - W * 0.75)
	label("TARGET "..i, left + 0.02, T - 0.02)
end
label("PLUGIN PANEL", -0.97, 0.0)
