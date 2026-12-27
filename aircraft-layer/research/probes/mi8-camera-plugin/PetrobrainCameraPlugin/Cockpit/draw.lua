-- Shared by both displays: textured box, text label and black background.
dofile(LockOn_Options.common_script_path.."elements_defs.lua")
SetScale(FOV)

H = GetAspect()

function quad(material, left, top, right, bottom)
	local e = CreateElement "ceTexPoly"
	e.vertices   = {{left, top}, {right, top}, {right, bottom}, {left, bottom}}
	e.indices    = {0, 1, 2, 0, 2, 3}
	e.tex_coords = {{0, 0}, {1, 0}, {1, 1}, {0, 1}}
	e.material   = material
	Add(e)
end

function label(text, x, y)
	local e = CreateElement "ceStringPoly"
	e.material      = "font_general"
	e.value         = text
	e.alignment     = "LeftTop"
	e.init_pos      = {x, y, 0}
	e.stringdefs    = {0.012, 0.012, 0, 0}
	e.use_mipfilter = true
	Add(e)
end


function backing(top, bottom)
	local e = CreateElement "ceMeshPoly"
	e.primitivetype = "triangles"
	e.vertices      = {{-1, top}, {1, top}, {1, bottom}, {-1, bottom}}
	e.indices       = {0, 1, 2, 0, 2, 3}
	e.material      = "BLACK2"
	Add(e)
end
