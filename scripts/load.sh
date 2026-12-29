#!/usr/bin/env bash
# Load data/snapshot into the database on AWS. Runs inside the VPC, because the database has no public address.
# Safe to repeat: rows that already exist are left alone.
set -euo pipefail
cd "$(dirname "$0")/../infra"
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1
out() { node -p "require('./outputs.json').Amends.$1"; }

task=$(aws ecs run-task --cluster "$(out ClusterName)" --task-definition "$(out ApiTaskFamily)" --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[$(out TaskSubnets)],securityGroups=[$(out ApiGroup)],assignPublicIp=ENABLED}" \
  --overrides '{"containerOverrides":[{"name":"main","command":["python","-m","amends.snapshot","load"]}]}' \
  --tags key=project,value=amends --query 'tasks[0].taskArn' --output text)
echo "started $task"
aws ecs wait tasks-stopped --cluster "$(out ClusterName)" --tasks "$task"
aws ecs describe-tasks --cluster "$(out ClusterName)" --tasks "$task" \
  --query 'tasks[0].containers[0].{exit:exitCode,reason:reason}' --output text
