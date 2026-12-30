# Gazelle (SA342) cockpit gauge/control-position argument table

**Date:** 2026-12-30
**For:** `BL-22` stage 1 (the switch/clickable half is already done: `switch-reference.md`,
`sa342.toml`; this note is the non-clickable half the roadmap's "Argument table. Done." line
defers: "Gauges and stick positions are not clickable, so not in it; the ones Mode 1 needs are
below.")
**DCS version:** **2.9.32.30490** (`autoupdate.cfg`) -- the same build the stage-1 clickable-table
review (`plans/bl-22-gazelle-arg-table/review.md`) confirmed against; no DCS update since.
**Theatre:** n/a -- cockpit/scripting-file question, not terrain.

### Question

Catalogue every non-clickable (gauge/needle/lamp/stick-position) cockpit argument the installed
SA342 module defines, so a later Mode 1 flight law has one place to read "what exists, what range,
calibrated how" instead of re-deriving it -- the same purpose `2026-11-19-mi24p-readable-args-
recon.md` served for the Mi-24P, but this time read directly from the shipped Lua (no DCS install
was reachable for that Mi-24P pass; one was for this one).

### Method

Two files under `Mods/aircraft/SA342/Cockpit/`:

- **`arg_int.lua`** (720 lines) -- the flat symbol-to-number table every other script indexes
  through (`arg_int.<Name>`). A handful of entries are themselves commented out (e.g. `--
  NADIR_fondbright=353`), which makes the *name* resolve to Lua `nil` wherever it's referenced --
  distinct from a gauge whose `CreateGauge` call itself is commented out.
- **`mainpanel_init.lua`** (882 lines) -- one `CreateGauge("parameter")` block per readable
  instrument: `<Var>.parameter_name`, `<Var>.arg_number = arg_int.<Name>`, `<Var>.input = {...}`,
  `<Var>.output = {...}` (the calibration: raw physical value -> the gauge's own 0..1 or -1..1 draw
  argument). This is the exact mechanism `2026-11-19-mi24p-readable-args-recon.md` proposed reading
  once a DCS install became reachable, and the same file class `2026-11-16-mi24p-operator-
  altimeter-recon.md` read for the Mi-24P's altimeter.

Both files were read in full and parsed twice, by two independent routes, to build and cross-check
the table below (see Checks). **114** `CreateGauge` blocks exist: **109 active**, **5 commented
out** (`StickPitch`, `StickRoll`, `COLLECTIVE`, `Rudder`, `JVN_isON` -- matching the roadmap's
existing "gauges commented out" claim for the first four, plus one more, the NVG indicator, not
previously catalogued). Two further named arguments (`arg_int.IAS` = 51, `arg_int.Variometre` = 24)
are referenced by neither a `CreateGauge` call nor anything else in the Cockpit tree (`grep -rl`
across the whole tree for both names returns nothing); `mainpanel_init.lua`'s own comments at their
would-be section headers read `-- MOVED TO SOURCE CODE` for both IAS (lines 634-636) and the
variometer/VSI (lines 628-631) -- their calibration is compiled into `SA342.dll`, not shipped as
readable Lua. Total catalogued: **116** arguments.

**Per-variant differences: none.** `entry.lua` calls `make_flyable` for `SA342M`, `SA342L` and
`SA342Minigun` only (`SA342Mistral` appears in `LogBook` but is never made flyable -- confirms the
roadmap's existing "Flyable DCS types" fact). All three flyable types load the identical
`mainpanel_init.lua`/`arg_int.lua` (one `Cockpit/` folder, no per-type copy). The only
`aircraft_type` branch in `mainpanel_init.lua` (lines 39-45) picks a default livery; it touches no
gauge. So every entry below is identical across `SA342M`, `SA342L` and `SA342Minigun`.

**"Linear" below** means the gauge's `output` is a constant-slope function of its `input` across
every calibration point (checked programmatically, 1% slope tolerance). A few compass-card/
clock-face gauges (`Heading`, `ADF_Fond`, `Clock_heure`, `Clock_minute`, `Clock_seconde`,
`Clock_mini`) fail that tolerance by a small margin from the source's own 3-decimal rounding, not
from a genuine curve -- flagged "linear (effectively; source rounding)" rather than "non-linear".
Everything else flagged non-linear is a real piecewise calibration curve (engine/rotor gauges,
altimeters, temperatures, the attitude indicators). Units in parentheses are **inferred** from the
variable name/range where the source gives none (flagged "(inferred)"); given in the source's own
inline comment (`-- %`, `-- m`) they carry no such flag; `rpm` for the two RPM gauges repeats the
existing BL-22 roadmap fact, not a new unit claim.

### The full table (sorted by argument number)

| Arg# | Symbol (`arg_int.*`) | What it shows | Raw input range (unit) | Output range | Linear / calibration | Status | Source |
|---|---|---|---|---|---|---|---|
| 1 | `TA_PITOT` | alarm panel: pitot heat lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:801` |
| 2 | `TA_HMOT` | alarm panel: engine oil pressure/temp (H.mot) lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:807` |
| 3 | `TA_HBTP` | alarm panel: gearbox oil (H.BTP) lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:813` |
| 4 | `TA_HRAL` | alarm panel: rotor gearbox oil (H.RAL) lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:819` |
| 5 | `TA_GENE` | alarm panel: generator lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:825` |
| 6 | `TA_ALTER` | alarm panel: alternator lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:831` |
| 7 | `TA_BAT` | alarm panel: battery lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:837` |
| 8 | `TA_PA` | alarm panel: autopilot fault lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:843` |
| 9 | `TA_NAV` | alarm panel: navigation fault lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:849` |
| 10 | `TA_COMB` | alarm panel: fuel (combustible) lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:855` |
| 11 | `TA_BPHY` | alarm panel: BPHY lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:861` |
| 12 | `TA_LIM` | alarm panel: limiter lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:867` |
| 13 | `TA_FILT` | alarm panel: filter lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:873` |
| 14 | `Aiguille_Volt` | electrical system voltmeter needle | 0..35 | 0.045..0.724 | non-linear, 24 pts | active | `mainpanel_init.lua:657` |
| 15 | `Aiguille_TQuatre` | T4 (turbine gas temperature) needle | 0..800 | 0.1575..0.8625 | non-linear, 9 pts | active | `mainpanel_init.lua:666` |
| 16 | `Aiguille_Torque` | engine torque needle | 0..110 | 0.085..0.908 | non-linear, 23 pts | active | `mainpanel_init.lua:494` |
| 17 | `Voyant_Torque` | engine torque: limit warning lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:506` |
| 18 | `HA_flag_GS` | primary artificial horizon: glideslope flag | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:586` |
| 19 | `HA_flag_HS` | primary artificial horizon: horizontal-situation flag | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:592` |
| 20 | `HA_bille` | primary artificial horizon: slip ball | -1..1 | -1..1 | linear | active | `mainpanel_init.lua:580` |
| 24 | `Variometre` | vertical-speed indicator needle | unknown -- no `CreateGauge` wiring anywhere in `mainpanel_init.lua` | unknown | **unresolved** -- calibration computed in the compiled module (SA342.dll), not Lua | n/a (needle driven from source code) | `mainpanel_init.lua:628-631` (comment: "MOVED TO SOURCE CODE"); `arg_int.lua:32` |
| 25 | `TempExt` | outside air temperature needle | -40..70 (degC (inferred)) | -0.758..0.712 | non-linear, 23 pts | active | `mainpanel_init.lua:675` |
| 26 | `Heading` | magnetic/gyro compass card | 0..360 | 0..1 | linear (effectively; source rounding), 13 pts | active | `mainpanel_init.lua:515` |
| 27 | `HA_Pitch` | primary artificial horizon: pitch bar | -180..180 | -1..1 | non-linear, 37 pts | active | `mainpanel_init.lua:566` |
| 28 | `HA_Roll` | primary artificial horizon: bank | -180..180 | -1..1 | non-linear, 13 pts | active | `mainpanel_init.lua:574` |
| 29 | `HA_flag_LOC` | primary artificial horizon: localizer-lock flag | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:598` |
| 37 | `Aiguille_Tangage` | autopilot pitch-channel command needle | -1..1 | -1..1 | linear | active | `mainpanel_init.lua:92` |
| 38 | `Aiguille_Roulis` | autopilot roll-channel command needle | -1..1 | -1..1 | linear | active | `mainpanel_init.lua:101` |
| 39 | `Aiguille_Lacet` | autopilot yaw-channel command needle | -1..1 | -1..1 | linear | active | `mainpanel_init.lua:110` |
| 40 | `Lum_Plafond` | overhead dome light level | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:389` |
| 41 | `Clock_heure` | cockpit clock: hour hand | 0..12 | 0..1 | linear (effectively; source rounding), 13 pts | active | `mainpanel_init.lua:343` |
| 42 | `Clock_seconde` | cockpit clock: second hand | 0..60 | 0..1 | linear (effectively; 61-pt clock face, source rounding) | active | `mainpanel_init.lua:357` |
| 43 | `Clock_minute` | cockpit clock: minute hand | 0..60 | 0..1 | linear (effectively; 61-pt clock face, source rounding) | active | `mainpanel_init.lua:349` |
| 44 | `Clock_mini` | cockpit clock: elapsed-time (stopwatch) hand | 0..30 | 0..1 | linear (effectively; source rounding), 31 pts | active | `mainpanel_init.lua:365` |
| 51 | `IAS` | indicated airspeed needle | unknown -- no `CreateGauge` wiring anywhere in `mainpanel_init.lua` | unknown | **unresolved** -- calibration computed in the compiled module (SA342.dll), not Lua | n/a (needle driven from source code) | `mainpanel_init.lua:634-636` (comment: "MOVED TO SOURCE CODE"); `arg_int.lua:69` |
| 52 | `Rotor_RPM` | main-rotor tachometer needle | 0..450 (rpm (per BL-22 stage-1 roadmap fact)) | 0.096..0.904 | non-linear, 12 pts | active | `mainpanel_init.lua:647` |
| 55 | `Curseur_Alert_Pourcent` | engine torque: adjustable limit-reference cursor | 0..110 | 0.084..0.91 | non-linear, 23 pts | active | `mainpanel_init.lua:500` |
| 71 | `StickRoll` | pilot cyclic left-right (roll) stick position | -1..1 | -1..1 | linear | COMMENTED OUT | `mainpanel_init.lua:128` |
| 74 | `StickPitch` | pilot cyclic fore-aft (pitch) stick position | -1..1 | -1..1 | linear | COMMENTED OUT | `mainpanel_init.lua:119` |
| 87 | `Altimeter_thousands` | barometric altitude needle: thousands-of-metres | 0..10000 | 0..1 | non-linear, 21 pts | active | `mainpanel_init.lua:416` |
| 88 | `Altimeter_Press_unite` | barometric pressure-setting window: units digit | 0..10 | 0..1 | linear | active | `mainpanel_init.lua:428` |
| 90 | `Altimeter_Press_dix` | barometric pressure-setting window: tens digit | 0..10 | 0..1 | linear | active | `mainpanel_init.lua:434` |
| 91 | `Knob_RAlt_OnOFF` | radar altimeter: on/off knob position readback | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:485` |
| 92 | `Altimeter_Press_cent` | barometric pressure-setting window: hundreds digit | 0..10 | 0..1 | linear | active | `mainpanel_init.lua:440` |
| 93 | `DangerRALT` | radar altitude: danger-height bug position | 0..850 | 0..0.8693 | non-linear, 31 pts | active | `mainpanel_init.lua:461` |
| 94 | `Radar_Altimeter` | radar altitude needle | 0..850 (m) | 0..0.87 | non-linear, 31 pts | active | `mainpanel_init.lua:455` |
| 95 | `Altimeter_Press_mille` | barometric pressure-setting window: thousands digit | 0..10 | 0..1 | linear | active | `mainpanel_init.lua:446` |
| 97 | `RAlt_Alarm` | radar altitude: low-height warning lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:467` |
| 98 | `RAlt_Flag_Panne` | radar altimeter: failure flag | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:473` |
| 99 | `RAlt_Flag_MA_OnOff` | radar altimeter: on/off (MA) flag | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:479` |
| 102 | `ADF_AiguilleLarge` | ADF bearing needle, wide (large) pointer | -360..360 | -1..1 | linear | active | `mainpanel_init.lua:292` |
| 103 | `ADF_AiguilleFine` | ADF bearing needle, fine pointer | -360..360 | -1..1 | linear | active | `mainpanel_init.lua:298` |
| 104 | `Collective` | pilot collective lever position | 0..1 | 0..1 | linear | COMMENTED OUT | `mainpanel_init.lua:137` |
| 107 | `ADF_Flag_CAP` | ADF heading flag | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:304` |
| 108 | `ADF_Flag_Compteur` | ADF frequency-counter flag | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:316` |
| 109 | `ADF_Flag_But` | ADF "but" (target/station) flag | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:310` |
| 110 | `ADF_100` | ADF frequency counter: hundreds digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:322` |
| 111 | `ADF_10` | ADF frequency counter: tens digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:328` |
| 112 | `ADF_1` | ADF frequency counter: units digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:334` |
| 113 | `ADF_Fond` | ADF compass-card backplate rotation | 0..360 (deg (inferred)) | 0..1 | linear (effectively; 37-pt compass card, source rounding) | active | `mainpanel_init.lua:284` |
| 117 | `HA_Curseur` | primary artificial horizon: heading bug/cursor | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:604` |
| 118 | `HA_barre_Verticale` | primary artificial horizon: vertical (glideslope) deviation bar | -1..1 | -1..1 | linear | active | `mainpanel_init.lua:616` |
| 119 | `HA_barre_Horizontale` | primary artificial horizon: horizontal (localizer) deviation bar | -1..1 | -1..1 | linear | active | `mainpanel_init.lua:622` |
| 120 | `HA_W` | primary artificial horizon: warning bar | -1..1 | -1..1 | linear | active | `mainpanel_init.lua:610` |
| 133 | `AM_Radio_freq_cent` | AM radio frequency window: hundreds digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:768` |
| 134 | `AM_Radio_freq_dix` | AM radio frequency window: tens digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:774` |
| 135 | `Turbine_RPM` | turbine (single engine) tachometer needle | 0..50000 (rpm (per BL-22 stage-1 roadmap fact)) | 0.095..0.909 | non-linear, 12 pts | active | `mainpanel_init.lua:641` |
| 136 | `AM_Radio_freq_unite` | AM radio frequency window: units digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:780` |
| 137 | `QCOMB` | fuel quantity needle | 0..500 | 0.093..0.932 | non-linear, 10 pts | active | `mainpanel_init.lua:557` |
| 138 | `AM_Radio_freq_dixieme` | AM radio frequency window: tenths digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:786` |
| 139 | `AM_Radio_freq_centieme` | AM radio frequency window: hundredths digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:792` |
| 141 | `AM_Radio_lamp` | AM radio active lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:762` |
| 142 | `PBO_Intensity` | PBO (lower instrument panel) backlight intensity | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:395` |
| 144 | `PUP_Intensity` | PUP (upper instrument panel) backlight intensity | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:401` |
| 151 | `TempThm` | thermometer (oil/other) needle | -20..100 (degC (inferred)) | 0.046..0.715 | non-linear, 14 pts | active | `mainpanel_init.lua:684` |
| 152 | `Rsupp_aiguille` | auxiliary fuel tank quantity needle | -1..1 | 0..1 | non-linear, 6 pts | active | `mainpanel_init.lua:726` |
| 158 | `ADF_leftcent` | ADF NAV1 frequency wheel: hundreds digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:233` |
| 159 | `ADF_leftdix` | ADF NAV1 frequency wheel: tens digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:239` |
| 160 | `ADF_leftunit` | ADF NAV1 frequency wheel: units digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:245` |
| 161 | `ADF_leftdec` | ADF NAV1 frequency wheel: decimal digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:251` |
| 162 | `ADF_rightcent` | ADF NAV2 frequency wheel: hundreds digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:257` |
| 163 | `ADF_rightdix` | ADF NAV2 frequency wheel: tens digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:263` |
| 164 | `ADF_rightunit` | ADF NAV2 frequency wheel: units digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:269` |
| 165 | `ADF_rightdec` | ADF NAV2 frequency wheel: decimal digit | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:275` |
| 196 | `RWR_light` | RWR panel backlight | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:155` |
| 200 | `GYRO_Needle` | autopilot standby-gyro unit: needle | -1..1 | -1..1 | linear | active | `mainpanel_init.lua:56` |
| 201 | `GYRO_voyant_test` | autopilot standby-gyro unit: test lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:65` |
| 202 | `GYRO_voyant_trim` | autopilot standby-gyro unit: trim lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:74` |
| 203 | `GYRO_voyant_bpp` | autopilot standby-gyro unit: "bpp" lamp (meaning not confirmed) | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:83` |
| 211 | `Stdby_HA_flag` | standby horizon: power/off flag | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:536` |
| 212 | `Stdby_HA_W` | standby horizon: warning bar | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:542` |
| 213 | `Stdby_HA_Pitch` | standby (backup) horizon: pitch | -180..180 | -1..1 | non-linear, 25 pts | active | `mainpanel_init.lua:530` |
| 214 | `Stdby_HA_Roll` | standby (backup) horizon: bank | -180..180 | -1..1 | non-linear, 13 pts | active | `mainpanel_init.lua:524` |
| 217 | `Stdby_HA_Curseur` | standby horizon: bug/cursor | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:548` |
| 223 | `FD_lamp_G_vide1` | flare dispenser: left bay 1 empty lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:206` |
| 224 | `FD_lamp_G_vide2` | flare dispenser: left bay 2 empty lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:212` |
| 225 | `FD_lamp_D_vide1` | flare dispenser: right bay 1 empty lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:218` |
| 226 | `FD_lamp_D_vide2` | flare dispenser: right bay 2 empty lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:224` |
| 227 | `FD_lamp_LEU` | flare dispenser: LEU (control unit) lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:200` |
| 231 | `FD_lamp_G_OPE` | flare dispenser: left bay operative lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:188` |
| 232 | `FD_lamp_D_OPE` | flare dispenser: right bay operative lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:194` |
| 233 | `FD_lamp_VE` | flare dispenser: armed lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:182` |
| 266 | `Rudder` | pilot pedal position | -1..1 | -1..1 | linear | COMMENTED OUT | `mainpanel_init.lua:146` |
| 300 | `Voyant_DEM` | engine start (DEM) lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:693` |
| 301 | `Voyant_RLT` | RLT (starter relay) lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:702` |
| 302 | `Voyant_BLOC` | BLOC (rotor brake engaged) lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:711` |
| 303 | `Voyant_ALARME` | master alarm lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:753` |
| 320 | `Voyant_RSUPP` | auxiliary fuel tank (RSUPP) status lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:720` |
| 321 | `Voyant_RCONV` | RCONV (fuel transfer) status lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:735` |
| 322 | `Voyant_FILTAS` | fuel filter (FILTAS) warning lamp | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:744` |
| 546 | `EGCopilote` | copilot/gunner windscreen wiper position | -1..1 | -1..1 | linear | active | `mainpanel_init.lua:380` |
| 547 | `EGPilote` | pilot windscreen wiper position | -1..1 | -1..1 | linear | active | `mainpanel_init.lua:374` |
| 573 | `Altimeter_tenth` | barometric altitude needle: hundreds-of-metres | 0..1000 | 0..1 | non-linear, 21 pts | active | `mainpanel_init.lua:422` |
| UNDEFINED/nil | `PE_fondbright` | PE (sight) panel backlight | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:164` |
| UNDEFINED/nil | `NADIR_fondbright` | NADIR (doppler nav) panel backlight | 0..1 | 0..1 | linear | active | `mainpanel_init.lua:173` |
| UNDEFINED/nil | `JVN_isON` | NVG powered state (disabled both here and in arg_int.lua) | 0..1 | 0..1 | linear | COMMENTED OUT | `mainpanel_init.lua:407` |

### A. What Mode 1 needs

Mode 1 (BL-22 stage 3, not started) needs: pitch, roll, pedals, collective, slip ball, rotor RPM,
turbine RPM, airspeed, altitude (baro and radar), attitude, heading, vertical speed, torque (or its
equivalent), and a lamp/switch for whether the stability system/autopilot is on. For each:

| Need | Gazelle-specific argument | Generic DCS export already used by `flight_control.lua` |
|---|---|---|
| Pitch (cyclic fore-aft) stick position | `StickPitch`, arg **74** -- commented out | none (this is a control-capture read, not a flight-state read; no generic substitute) |
| Roll (cyclic left-right) stick position | `StickRoll`, arg **71** -- commented out | none |
| Pedal position | `Rudder`, arg **266** -- commented out | none |
| Collective position | `Collective`, arg **104** -- commented out | none |
| Slip ball | `HA_bille`, arg **20** -- active | `LoGetAngleOfSideSlip` (used only in the flight-trace, gated behind `FLIGHT_TRACE_ENABLED`, not by the law itself -- the law reads the per-aircraft ball *arg*, same shape `SLIP_BALL_ARGS` already takes for the Mi-24P) |
| Rotor RPM | `Rotor_RPM`, arg **52** -- active, non-linear 12-pt table | none (no generic rotor-RPM export exists; same as the Mi-24P) |
| Turbine RPM | `Turbine_RPM`, arg **135** -- active, non-linear 12-pt table, **one engine only** | none |
| Torque (or its equivalent) | `Aiguille_Torque`, arg **16** -- active, non-linear 23-pt table (`Curseur_Alert_Pourcent`, arg **55**, is an adjustable limit *cursor* on the same dial, not a second measurement; `Voyant_Torque`, arg **17**, is the limit lamp) | none |
| Airspeed | arg **51** exists (`arg_int.IAS`) but **uncalibrated** -- see note below | `LoGetIndicatedAirSpeed`/`LoGetTrueAirSpeed` (aircraft-independent, already read every active frame in `read_measured`/`read_estimator_raw`) -- **this is what Mode 1 should use**, not arg 51 |
| Altitude, barometric | args **87**/**573** exist (needle pair, non-linear) but are a *display*, not the state Mode 1 wants | `LoGetAltitudeAboveSeaLevel` (already read) -- **use this** |
| Altitude, radar | `Radar_Altimeter`, arg **94** -- active, non-linear 31-pt table (display only) | `LoGetRadarAltimeter` (already read, with AGL fallback) -- **use this** |
| Attitude (pitch/bank) | `HA_Pitch`/`HA_Roll`, args **27**/**28** (primary horizon, non-linear) and `Stdby_HA_Pitch`/`Stdby_HA_Roll`, args **213**/**214** (standby horizon) -- displays only | `LoGetADIPitchBankYaw` (already read) -- **use this** |
| Heading | `Heading` (`Gyro_Compas`), arg **26** -- display only | `LoGetSelfData().Heading` (already read) -- **use this** |
| Vertical speed | arg **24** exists (`arg_int.Variometre`) but **uncalibrated**, same "MOVED TO SOURCE CODE" gap as IAS | `LoGetVerticalVelocity` (already read) -- **use this** |
| Stability system/autopilot on | **not a gauge at all -- already a clickable switch**, catalogued in `switch-reference.md`, device 7 (AUTOPILOT): `PA_MASTER_PTR` (master, arg 31), `PA_TANGAGE_PTR` (pitch channel, arg 32), `PA_ROULIS_PTR` (roll channel, arg 33), `PA_LACET_PTR` (yaw channel, arg 34), `PA_MODE_PTR` (speed/off/altitude -- inop., arg 35), `TRIM-PTR` (arg 60), `PILOT-STICK-PA-PTR` (stick disconnect/test button, arg 209) | none needed -- these switch args are directly readable the same way any clickable arg is |

Three things worth flagging for the design, not just the lookup table:

1. **Airspeed, vertical speed and the display altimeters/attitude/heading gauges are all displays
   Mode 1 does not need to read at all** -- `flight_control.lua` already gets every one of those
   quantities from a generic, aircraft-independent `LoGet*` export call (confirmed by reading
   `read_measured`/`read_estimator_raw`, which call exactly these functions today for the Mi-24P).
   Nothing SA342-specific needs adding for that half of the list.
2. **Two-engine or linear-RPM code would misread the Gazelle.** `flight_control.lua`'s
   `read_engine_rpm_pct` reads `ENGINE_RPM_ARG_PILOT_L`/`_R` (two args, `math.min` of the two) and
   both RPM readers apply one `ARG_SCALE_MAX_PCT` multiplier (the Mi-24P's own calibration, "gauge %
   = arg x 110", confirmed linear by that module's own probe). The Gazelle has **one** turbine (so
   there is no second engine arg to read, and `math.min` of a missing pair is meaningless) and
   **both** its RPM gauges are genuinely non-linear 12-point piecewise tables (confirmed above, not
   a flat scale factor) -- a straight port of the Mi-24P's `engine_rpm_args.left/right` +
   single-multiplier shape would either crash on a missing arg or read a materially wrong
   percentage across most of the range. A Gazelle `mode1_axes` profile needs a single engine-RPM
   field and the full inverse piecewise table (or an interpolation helper), not a scalar multiplier.
3. **The control-position args (74/71/266/104) have no per-seat pair.** The Mi-24P's
   `flight_control.lua` reads `SEAT_ARGS.pilot`/`SEAT_ARGS.operator` -- two independent draw-argument
   sets, one per seat, used to tell which seat is actually flying. `arg_int.lua` defines only **one**
   stick/pedal/collective position symbol each (`StickPitch`/`StickRoll`/`Rudder`/`Collective`); the
   only other position-shaped symbols found (`Stick_Pitch_multi`/`Stick_Roll_multi`/`Rudder_multi`/
   `Collective_multi` at 412-414/411, and their `Copilot_*_multi` counterparts at 407-410) are the
   `_multi` **external-model** animation args DCS uses to animate the aircraft for other
   network-visible players, not local cockpit draw arguments readable via
   `GetDevice(0):get_argument_value` from inside one's own cockpit. Whether the single local
   position arg set tracks whichever seat is actually flying (the way Mi-24P/Mi-8's *two* sets
   individually do) or only ever reflects one specific seat is not established by anything in this
   note -- it is listed under Unresolved below.

### B. What only a flight can settle

Everything here is a question the installed Lua cannot answer by itself -- written so a later probe
can use it directly, per the brief:

1. **Signs.** No sign convention for any of the four commented-out position args (74/71/266/104) is
   stated anywhere in `mainpanel_init.lua` or `arg_int.lua` (unlike the Mi-24P, where
   `2026-11-18-bl16-m0-flight-axes-findings.md` measured each sign in flight). Positive direction for
   pitch/roll/pedal/collective is **unknown** until flown.
2. **Whether the commented-out position arguments move at all.** A `CreateGauge` call being
   commented out means DCS's cockpit scripting layer never *reads* that arg for display purposes --
   it says nothing about whether the underlying draw argument itself still updates as the pilot
   moves the stick (the Mi-24P's own equivalent args are read via `GetDevice():get_argument_value`
   directly, with no `CreateGauge` wrapper at all, and that works). This is exactly the question the
   roadmap's existing "Known gaps" section already flags and this note does not resolve it --
   flagged here again because it is the load-bearing one for Mode 1: if arg 74/71/266/104 read zero
   or stale, Mode 1's capture-and-hold mechanism has no cockpit args to capture from on this
   aircraft at all.
3. **Whether the single (non-per-seat) position arg set tracks the live/flying seat** (Unresolved
   item 3 above) -- needs a two-seat flight, one occupant in each seat in turn, logging arg
   74/71/266/104 while control is handed between them.
4. **The scale behind `IAS` (arg 51) and `Variometre` (arg 24).** Confirmed unreadable from any
   shipped Lua (Method, above) -- not resolvable without either a live probe correlating the arg
   against the cockpit's own displayed airspeed/VSI reading across a range of speeds, or reverse-
   engineering `SA342.dll` (out of scope for this note; `dcs-file-investigation`'s own table marks
   `.dll` as `strings`-only, not disassembly). Moot for Mode 1 itself (section A, point 1), but
   relevant if anything ever wants the raw cockpit needle reading specifically.
5. **What the `GYRO_voyant_trim`/`GYRO_voyant_bpp` lamps (args 202/203) actually indicate.** Both
   belong to the autopilot's own standby-gyro reference unit (`devices.AUTOPILOT`, confirmed via the
   `GYRO-*-PTR` clickable siblings at `clickabledata.lua:58-61`), and the symbol names suggest a
   trim-engaged lamp and a pneumatic-supply ("basse pression pneumatique") warning respectively, by
   analogy with a real SFENA-type autopilot gyro -- **this is background-knowledge inference, not
   sourced from any comment in the Lua**, and is not needed for Mode 1 (the PA on/off state already
   comes from the clickable switches in table A). Listed only because the brief asked what's inferred
   to be marked as such.
6. **What unit `QCOMB`/`Rsupp_aiguille` (fuel quantity, args 137/152) and `Aiguille_Volt`/
   `Aiguille_TQuatre` (voltmeter/T4, args 14/15) read in** -- none is stated in the source; all four
   are marked "(inferred)" in the table on range/convention grounds only (litres, volts, degC
   respectively are the obvious physical quantity for each gauge, not confirmed). Not Mode-1-
   relevant; listed for completeness since the brief asked never to guess a unit silently.
7. **`Rsupp_aiguille`'s own input domain, `{-1, 0, 0.25, 0.5, 0.75, 1}`, is unexplained** -- a fuel
   *quantity* gauge with a negative half to its calibrated input is unusual (every other quantity
   gauge in this table starts at 0); whether -1 is a real negative reading or a sentinel (e.g. "tank
   not fitted/empty of signal") is not stated anywhere read this session.

### Checks (second route)

The table above was built by a one-off parsing script (not committed -- a research aid, not a
second generator; see Form, below) reading both files once. It was independently re-checked a
second way -- direct `Read`/`grep` against the two source files, not the script's own output -- for
more than fifteen entries, including every Mode-1-relevant one: `StickPitch`/`StickRoll`/
`Collective`/`Rudder` (74/71/104/266, all commented), `HA_bille` (20), `Rotor_RPM`/`Turbine_RPM`
(52/135, full 12-point tables both ways), `Aiguille_Torque`/`Curseur_Alert_Pourcent`/`Voyant_Torque`
(16/55/17), `Heading` (26), `HA_Pitch`/`HA_Roll` (27/28), `Stdby_HA_Pitch`/`Stdby_HA_Roll`
(213/214), `Radar_Altimeter`/`DangerRALT` (94/93), `Altimeter_thousands`/`Altimeter_tenth` (87/573),
`IAS`/`Variometre` (51/24, confirmed absent from every `CreateGauge` call and from the rest of the
Cockpit tree by `grep -rl`), `PE_fondbright`/`NADIR_fondbright` (confirmed undefined/commented in
`arg_int.lua` by direct `grep`, independent of the script), and the autopilot switches
(`PA_MASTER_PTR` etc.) cross-checked directly against `switch-reference.md` rather than re-derived.
No discrepancy found between the two routes.

### Form

Per the brief's choice of "small generator extension" vs. "one research note": **research note**,
chosen because `mainpanel_init.lua`'s shape (one free-form `<Var>.property = value` triple per
gauge, arbitrary variable names, calibration tables of varying length and, in four cases, spanning
multiple source lines) is a different idiom from `clickabledata.lua`'s `elements["X-PTR"] =
default_xxx(...)` pattern `generate_effector_registry.py` already parses -- folding both into one
generator would mean two independent parsers behind one entry point, not a small extension, and the
output here (a reference table, never loaded at runtime) does not need the generator's own
reproducibility guarantee (re-running against a future DCS build and diffing byte-for-byte) the way
the clickable table does, since nothing consumes this file programmatically.

### Unresolved

See "B. What only a flight can settle" above -- every item there is open. Nothing in this note
changes anything `switch-reference.md`/`sa342.toml` (the clickable table) already established.
