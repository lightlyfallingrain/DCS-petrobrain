"""In-flight world data gathering (WM-M12, `plans/wm-m12/plan.md`).

world-model asks DCS, through the aircraft-layer collector, for raw terrain
height and surface type on the 100 m lattice of one snail cell at a time,
and stores the answers in the theatre's probe store. Only cells near the
player that the store does not hold yet are asked for, ahead first.

`lattice` turns a cell into request runs, `planner` orders the queue,
`ingest` stores an answer, `client` talks to the collector, and
`__main__` runs the loop as its own process so the query API stays
read-only.
"""
