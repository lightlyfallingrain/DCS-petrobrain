source petrobrain.env

if [[ ! -f "$1" ]]
then
    echo usage $0 mission-file.miz
    exit 1
fi

set -e

MIZ=$1
KEY=$(shasum -a 256 "$MIZ" | cut -d' ' -f1)
curl -X PUT --data-binary @"$MIZ" http://$MISSION_INTERPRETER_IP:7802/missions/$KEY
curl -X POST http://$MISSION_INTERPRETER_IP:7802/readings/$KEY/full
