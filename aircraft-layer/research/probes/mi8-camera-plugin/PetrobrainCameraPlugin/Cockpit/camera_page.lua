-- Lower part of the area. Same structure as the game's CARGO_CAM_base_page.lua: a "tv_control" frame with the picture on it.
dofile(LockOn_Options.script_path.."draw.lua")
dofile(LockOn_Options.script_path.."config.lua")

local L, R, T, B = -0.45, 0.45, -H * 0.2, -H * 0.97

label("OWN CAMERA, render id "..string.format("%d", RENDER_ID), -0.97, -H * 0.14)

local frame = CreateElement "ceMeshPoly"
frame.name          = "fr"
frame.primitivetype = "lines"
frame.material      = "BLACK2"
frame.vertices      = {{L, T}, {R, T}, {R, B}, {L, B}}
frame.indices       = {0, 1, 1, 2, 2, 3, 3, 0}
frame.controllers   = {{"tv_control"}}
Add(frame)

local picture = CreateElement "ceTexPoly"
picture.name           = "own_camera_picture"
picture.vertices       = {{L, T}, {R, T}, {R, B}, {L, B}}
picture.indices        = {0, 1, 2, 0, 2, 3}
picture.tex_coords     = {{0, 0}, {1, 0}, {1, 1}, {0, 1}}
picture.material       = "render_target_"..string.format("%d", RENDER_ID)
picture.parent_element = frame.name
Add(picture)
