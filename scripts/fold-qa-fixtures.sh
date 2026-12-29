#!/usr/bin/env bash
# Usage: bash scripts/fold-qa-fixtures.sh [path/to/fold-workspace]
# Starts two isolated production servers in the foreground. Ctrl+C stops both.
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/.." && pwd -P)
repo=$(cd "${1:-$root/../fold-workspace}" && pwd -P)
artifacts="$root/artifacts/foldqa/fixtures"
mkdir -p "$artifacts"
workspace=$(mktemp -d "$artifacts/run-XXXXXXXX")
echo "Fixture directory: $workspace"
before=c9a4620a9f2df4f749ad37f90294af8ffd056871
after=4142daab5284e5fb196cbae9deb04e1bc11ba9a8
node -e 'const [a,b]=process.versions.node.split(".").map(Number); if(!((a===22&&b>=13)||a>=24))throw Error("Use Node 22.13+ (22.x) or 24+")'
# Use a clean environment. npm can read its local package cache, never the Fold checkout's runtime configuration.
clean=(env -i "PATH=$PATH" "HOME=$workspace" "TMPDIR=${TMPDIR:-/tmp}" "TZ=Asia/Seoul" "NEXT_TELEMETRY_DISABLED=1" "CI=1")
cache=${npm_config_cache:-$HOME/.npm}
for port in 4731 4732; do
  node -e 'require("node:net").createServer().listen(+process.argv[1],"127.0.0.1",function(){this.close()})' "$port"
done
build() {
  local label=$1 revision=$2 path="$workspace/$1"
  mkdir "$path" "$path-data"
  git -C "$repo" archive --format=tar "$revision" | tar -xf - -C "$path"
  (
    cd "$path"
    "${clean[@]}" "npm_config_cache=$cache" npm ci --prefer-offline --no-audit --no-fund --ignore-scripts
    "${clean[@]}" "FOLD_DATA_DIR=$path-data" npm run build
  ) > "$path-build.log" 2>&1 || { tail -40 "$path-build.log" >&2; return 1; }
  echo "Built $revision"
}
build before "$before" & first_build=$!
build after "$after" & second_build=$!
status=0
wait "$first_build" || status=1
wait "$second_build" || status=1
if [ "$status" -ne 0 ]; then exit 1; fi
cmp "$workspace/before/src/lib/seed.ts" "$workspace/after/src/lib/seed.ts"
cmp "$workspace/before/package-lock.json" "$workspace/after/package-lock.json"
first_pid='' second_pid=''
stop() {
  for child in "$first_pid" "$second_pid"; do
    if [ -n "$child" ]; then kill -TERM "$child" 2>/dev/null || true; fi
  done
}
trap stop EXIT
trap 'exit 130' INT TERM
start() {
  local label=$1 port=$2 path="$workspace/$1"
  (
    cd "$path"
    exec "${clean[@]}" "FOLD_DATA_DIR=$path-data" node node_modules/next/dist/bin/next start --hostname 127.0.0.1 --port "$port"
  ) > "$path-server.log" 2>&1 &
  local pid=$!
  if [ "$label" = before ]; then first_pid=$pid; else second_pid=$pid; fi
  for i in {1..150}; do
    if ! kill -0 "$pid" 2>/dev/null; then cat "$path-server.log" >&2; return 1; fi
    if curl --noproxy '*' --max-time 2 -fs "http://127.0.0.1:$port/api/board" -o "$path-board.json"; then
      curl --noproxy '*' --max-time 15 -fs "http://127.0.0.1:$port/?p=orbit" -o /dev/null
      return 0
    fi
    sleep .2
  done
  cat "$path-server.log" >&2
  return 1
}
start before 4731
# Fold's seed uses relative dates. Copy only this newly generated fixture to
# make every field identical, even the timestamps. The worktrees stay separate.
node --input-type=module - "$workspace" <<'JS'
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
const path=process.argv[2]
const board=JSON.parse(readFileSync(path+"/before-board.json"))
if(board.revision!==1||!board.tasks.some(t=>t.id==="orbit-24"))throw Error("Unexpected board")
const db=new DatabaseSync(path+"/after-data/board.sqlite")
db.exec("CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY CHECK (id = 1), board TEXT NOT NULL)")
db.prepare("INSERT OR REPLACE INTO workspace (id,board) VALUES (1,?)").run(JSON.stringify(board))
db.close()
JS
start after 4732
node --input-type=module - "$workspace" "$before" "$after" "$first_pid" "$second_pid" <<'JS'
import { readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import assert from "node:assert/strict";
const [dir,before,after,oldPid,newPid]=process.argv.slice(2)
const read=f=>readFileSync(dir+'/'+f,'utf8')
const sha=s=>createHash("sha256").update(s).digest("hex")
const seed=JSON.parse(read('before-board.json'))
assert.deepEqual(seed,JSON.parse(read('after-board.json')))
const orbit=seed.tasks.filter(t=>t.projectId==='orbit')
const versions=[["before",before,4731,oldPid],["after",after,4732,newPid]].map(([label,revision,port,pid])=>({
  label,revision,port,pid:Number(pid),url:'http://127.0.0.1:'+port+'/?p=orbit',
  next:JSON.parse(read(label+'/node_modules/next/package.json')).version,buildId:read(label+'/.next/BUILD_ID').trim()
}))
const manifest={versions,node:process.version,platform:process.platform,arch:process.arch,production:true,
  generated:new Date().toISOString(),build:'npm ci --prefer-offline --ignore-scripts && npm run build (next build --webpack)',
  lockSha256:sha(read('before/package-lock.json')),seedSourceSha256:sha(read('before/src/lib/seed.ts')),boardSha256:sha(JSON.stringify(seed)),
  revision:seed.revision,seed:'Fresh Fold demo seed replicated before startup of second server',tasks:seed.tasks.length,
  orbit:orbit.length,lanes:Object.fromEntries([...new Set(orbit.map(t=>t.status))].map(s=>[s,orbit.filter(t=>t.status===s).length]))}
writeFileSync(dir+'/manifest.json',JSON.stringify(manifest,null,2)+'\n')
console.log(JSON.stringify(manifest,null,2))
JS
echo "Ready. Stop both servers with Ctrl+C."
while kill -0 "$first_pid" 2>/dev/null && kill -0 "$second_pid" 2>/dev/null; do sleep 3; done
exit 1
