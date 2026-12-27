dofile(LockOn_Options.common_script_path.."elements_defs.lua")
dofile(LockOn_Options.script_path.."PetrobrainCameraTest/config.lua")
SetScale(FOV)

picture            = CreateElement "ceTexPoly"
picture.name       = "picture"
picture.vertices   = {{-1, 1}, {1, 1}, {1, -1}, {-1, -1}}
picture.indices    = {0, 1, 2, 0, 2, 3}
picture.tex_coords = {{0, 0}, {1, 0}, {1, 1}, {0, 1}}
picture.material   = "render_target_"..string.format("%d", RENDER_TARGET + 1)
Add(picture)

-- The game's own gun camera frame counter: shows whether the class thinks it is filming.
frame_number                = CreateElement "ceStringPoly"
frame_number.name           = "frame_number"
frame_number.alignment      = "RightBottom"
frame_number.material       = "font_general"
frame_number.init_pos       = {0.97, -0.6, 0}
frame_number.stringdefs     = {0.02, 0.008, 0, 0}
frame_number.use_mipfilter  = false
frame_number.screenspace    = ScreenType.SCREENSPACE_VOLUME
frame_number.controllers    = {{"frame_number"}}
frame_number.additive_alpha = true
Add(frame_number)
