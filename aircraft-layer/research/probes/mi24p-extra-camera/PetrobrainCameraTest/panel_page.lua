dofile(LockOn_Options.common_script_path.."elements_defs.lua")
SetScale(FOV)

local H = GetAspect()

local function quad(material, left, top, right, bottom)
	local e = CreateElement "ceTexPoly"
	e.vertices   = {{left, top}, {right, top}, {right, bottom}, {left, bottom}}
	e.indices    = {0, 1, 2, 0, 2, 3}
	e.tex_coords = {{0, 0}, {1, 0}, {1, 1}, {0, 1}}
	e.material   = material
	Add(e)
end

local function label(text, x, y)
	local e = CreateElement "ceStringPoly"
	e.material      = "font_general"
	e.value         = text
	e.alignment     = "LeftTop"
	e.init_pos      = {x, y, 0}
	e.stringdefs    = {0.012, 0.012, 0, 0}
	e.use_mipfilter = true
	Add(e)
end

local back = CreateElement "ceMeshPoly"
back.primitivetype = "triangles"
back.vertices      = {{-1, H}, {1, H}, {1, -H}, {-1, -H}}
back.indices       = {0, 1, 2, 0, 2, 3}
back.material      = "BLACK2"
Add(back)

for i = 1, 4 do
	local left = (i % 2 == 1) and -0.98 or 0.02
	local top  = (i <= 2) and (H - 0.02) or -0.02
	quad("render_target_"..i, left, top, left + 0.96, top - H + 0.06)
	label("TARGET "..i, left + 0.03, top - 0.03)
end
