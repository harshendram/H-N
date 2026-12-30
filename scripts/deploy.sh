#!/usr/bin/env bash
# Build the container and deploy everything to AWS. Needs Docker, Node, the AWS CLI and a filled-in .env file.
set -euo pipefail
cd "$(dirname "$0")/.."
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1

read_env() { sed -n "s/^$1=//p" .env | tr -d '\r'; }
secret=$(mktemp)
trap 'rm -f "$secret"' EXIT
adaption=$(read_env ADAPTION_API_KEY) # optional
printf '{"base_url":"%s","api_key":"%s","adaption_key":"%s"}' \
  "$(read_env AZURE_OPENAI_BASE_URL)" "$(read_env AZURE_OPENAI_API_KEY)" "$adaption" > "$secret"
if [ -n "$adaption" ]; then export WITH_ADAPTION=1; fi
file="file://$(cygpath -m "$secret" 2>/dev/null || echo "$secret")"
if aws secretsmanager describe-secret --secret-id amends/azure > /dev/null 2>&1; then
  aws secretsmanager put-secret-value --secret-id amends/azure --secret-string "$file" --query Name --output text
else
  aws secretsmanager create-secret --name amends/azure --secret-string "$file" \
    --tags Key=project,Value=amends --query Name --output text
fi

export CDK_DEFAULT_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
cd infra
pnpm install --frozen-lockfile --silent
cdk() { node node_modules/aws-cdk/bin/cdk deploy "$@" --require-approval never --progress events; }
cdk AmendsSite
export SITE_URL=$(aws cloudformation describe-stacks --region us-east-2 --stack-name AmendsSite --output text \
  --query "Stacks[0].Outputs[?OutputKey=='SiteUrl'].OutputValue" | tr -d '\r')
cdk Amends --exclusively --outputs-file outputs.json "$@"
bash ../scripts/site.sh
