source ./petrobrain.env
# BL-15 Stage 2 (plans/bl15-mission-start/plan-stage2.md, U3): the MI
# service runs in its own Mac terminal tab, started by hand -- questions
# are typed directly into this process's stdin, so it is deliberately
# NOT in launcher/src/launcher/services.py's _MAC table (whose services
# get a stdin pipe that is never written).
#
# No --host: server.py's own DEFAULT_HOST is 127.0.0.1, and loopback is
# the right default -- body-layer and this service share the Mac (U3),
# same reasoning run-brain.sh's own comment gives. --world-model-url's
# own default already matches run-world-model-api.sh's default port
# (7792), assuming both run on this same Mac too. Pass --host 0.0.0.0
# explicitly if body-layer ever ends up on a different box.
pushd ../mission-interpreter/
PYTHONPATH=src .venv/bin/python -m service \
    $@
popd
