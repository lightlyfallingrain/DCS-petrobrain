"""Bench sketch (DCS World video game add-on, toy only): writes a copy of the
flown one law with the two candidate heading changes of plan amendment 4,
switched by the environment variable TURN_VARIANT (unset: as flown; A: the
reference waits by slowing its clock; B: A plus steering the speed vector's
heading). Not the implementation: no guards, an environment switch.

Run from the repo root (the flown tree, `9a455e51` on branch
`test/bl-b154-flight-values`, is needed because the profile keys of the
stop-distance generator and `k_rate_pitch` are not on the feature branch yet):

    mkdir /tmp/flown
    git archive 9a455e51 aircraft-layer | tar -x -C /tmp/flown
    python3 plans/flight-law-one-law/bench/heading_candidate.py \
        /tmp/flown/aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua /tmp/law_cand.lua
    BENCH_ROOT=/tmp/flown/aircraft-layer/ ONE_LAW_LUA=/tmp/law_cand.lua TURN_VARIANT=B \
        luajit plans/flight-law-one-law/bench/turns.lua

`lead_wait_from=0.5` and the nose's `t_beta=2.5 lag=1.5 k_c=15` on the command
line of `turns.lua` give the other rows of the table in plan 1.14.
"""
import sys

src = open(sys.argv[1]).read()


def rep(old, new):
    global src
    assert src.count(old) == 1, (src.count(old), old[:60])
    src = src.replace(old, new)


rep(
    """    inp.ball = valid(measured, "ball")
""",
    """    inp.ball = valid(measured, "ball")
    inp.beta = valid(measured, "sideslip_deg")
    inp.psi_nose = inp.psi
""",
)

# The steered heading: the nose's heading plus the sideslip less its resting value.
rep(
    """    local e, goal_rate = 0.0, 0.0
    if nx.bank_hold_deg ~= nil then""",
    """    local VAR = os.getenv("TURN_VARIANT")
    if VAR == "B" and inp.psi ~= nil and inp.beta ~= nil then
        local beta = clamp(inp.beta, -15.0, 15.0)
        if nx.beta_rest == nil then nx.beta_rest = clamp(beta, -3.0, 3.0) end
        if math.abs(nx.ref_hdg.v) < profile.turn_settle_deg_s and math.abs(inp.phi or 0.0) < 5.0 then
            nx.beta_rest = clamp(nx.beta_rest + (beta - nx.beta_rest) * math.min(1.0, dt / 5.0), -3.0, 3.0)
        end
        inp.psi = wrap360(inp.psi + beta - nx.beta_rest)
    end
    local e, goal_rate = 0.0, 0.0
    if nx.bank_hold_deg ~= nil then""",
)

rep(
    """    local ref = M.advance_reference(nx.ref_hdg, e, goal_rate, heading_row(nx, inp, limits, profile, g_s), dt, pace, profile.one_law)
    ref.x = wrap360(ref.x)
    if inp.psi ~= nil then
        ref, bound = lead_bound_value(ref, inp.psi, inp.psi_dot, cfg.lead_heading_deg, true)
        nx.dbg_lead_hdg = bound
    end
    nx.ref_hdg = ref""",
    """    local ref
    if VAR == "A" or VAR == "B" then
        -- The reference waits: its clock slows from 1 at 0.8 of the lead to 0 at
        -- the lead, only when it is ahead of the aircraft the way it is going.
        local wait = 1.0
        if inp.psi ~= nil then
            local dir = sign(nx.ref_hdg.v)
            if math.abs(nx.ref_hdg.v) < 1e-6 then dir = sign(e + goal_rate) end
            local ahead = wrap180(nx.ref_hdg.x - inp.psi) * dir
            local lead = cfg.lead_heading_deg
            wait = clamp((lead - ahead) / ((1.0 - (cfg.lead_wait_from or 0.8)) * lead), 0.0, 1.0)
        end
        nx.wait_hdg = wait
        ref = M.advance_reference(nx.ref_hdg, e, goal_rate, heading_row(nx, inp, limits, profile, g_s), dt, pace * wait, profile.one_law)
        ref.x = wrap360(ref.x)
    else
        nx.wait_hdg = 1.0
        ref = M.advance_reference(nx.ref_hdg, e, goal_rate, heading_row(nx, inp, limits, profile, g_s), dt, pace, profile.one_law)
        ref.x = wrap360(ref.x)
        if inp.psi ~= nil then
            ref, bound = lead_bound_value(ref, inp.psi, inp.psi_dot, cfg.lead_heading_deg, true)
            nx.dbg_lead_hdg = bound
        end
    end
    nx.ref_hdg = ref""",
)

rep(
    """    local psi_dot_star = nx.ref_hdg.v
    if inp.psi ~= nil then""",
    """    local psi_dot_star = nx.ref_hdg.v * (nx.wait_hdg or 1.0)
    if inp.psi ~= nil then""",
)

# The in-band flag keeps reading the nose.
rep(
    """            and math.abs(wrap180(inp.psi - nx.heading_goal_deg)) <= limits.heading_band_deg""",
    """            and math.abs(wrap180((inp.psi_nose or inp.psi) - nx.heading_goal_deg)) <= limits.heading_band_deg""",
)

open(sys.argv[2], "w").write(src)
print("written", sys.argv[2])
