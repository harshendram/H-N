#!/usr/bin/env bash
# Run one project command inside AWS, next to the database, and bring back what it prints.
#   bash scripts/remote.sh [--to FOLDER] python -m amends.snapshot load
# Files that the command sends through its log (amends/parcel.py) are put into FOLDER.
set -euo pipefail
folder=""
if [ "$1" = "--to" ]; then folder=$(cd "$2" && pwd -W 2>/dev/null || pwd); shift 2; fi
cd "$(dirname "$0")/../infra"
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1 MSYS_NO_PATHCONV=1
out() { node -p "require('./outputs.json').Amends.$1"; }
command=$(node -p 'JSON.stringify({containerOverrides:[{name:"main",command:process.argv.slice(1)}]})' -- "$@")
cluster=$(out ClusterName)

task=$(aws ecs run-task --cluster "$cluster" --task-definition "$(out ApiTaskFamily)" --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[$(out TaskSubnets)],securityGroups=[$(out ApiGroup)],assignPublicIp=ENABLED}" \
  --overrides "$command" --tags key=project,value=amends --query 'tasks[0].taskArn' --output text)
echo "started ${task##*/}: $*" >&2
until [ "$(aws ecs describe-tasks --cluster "$cluster" --tasks "$task" --query 'tasks[0].lastStatus' --output text)" = STOPPED ]; do
  sleep 10
done
group=$(aws ecs describe-task-definition --task-definition "$(out ApiTaskFamily)" \
  --query 'taskDefinition.containerDefinitions[0].logConfiguration.options."awslogs-group"' --output text)
log=$(mktemp)
trap 'rm -f "$log"' EXIT
fetch() {
  aws logs filter-log-events --log-group-name "$group" --log-stream-names "api/main/${task##*/}" \
    --query 'events[].[message]' --output text > "$log"
}
# The last lines arrive some time after the task has ended, so read until nothing new comes.
seen=-1
for _ in $(seq 20); do
  sleep 5
  fetch
  now=$(wc -c < "$log")
  [ "$now" -gt 0 ] && [ "$now" = "$seen" ] && break
  seen=$now
done
grep -v '^PARCEL ' "$log" || true
if [ -n "$folder" ]; then (cd .. && uv run --no-sync python -m amends.parcel "$folder" < "$log"); fi
code=$(aws ecs describe-tasks --cluster "$cluster" --tasks "$task" --query 'tasks[0].containers[0].exitCode' --output text)
echo "exit $code" >&2
[ "$code" = 0 ]
