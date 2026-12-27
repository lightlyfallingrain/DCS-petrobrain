# To use AI

Microsandbox from 
https://microsandbox.dev/platform/local

## Create msb
```
msb create \
  --name petrobrain \
  --cpus 4 \
  --memory 8G \
  --net public \
  -v "$PWD:/workspace" \
  -w /workspace \
  python:3.12-bookworm
 ```

`msb exec --tty petrobrain -- bash` to access msb

install codex (or other AI tool)
```
apt-get update
apt-get install -y git curl ripgrep

curl -fsSL https://chatgpt.com/codex/install.sh | sh
```

run it
```
codex login --device-auth
codex --yolo
```

## normal use

`msb exec --tty petrobrain -- bash` to access msb, better make an alias/script for it
`codex --yolo` to open xodex with full access to files *within sandbox*


