#!/usr/bin/env bash
# Build the website and publish it on Amplify. scripts/deploy.sh runs this last; run it alone if only web/ changed.
set -euo pipefail
cd "$(dirname "$0")/.."
output() { aws cloudformation describe-stacks --region "$1" --stack-name "$2" --output text \
  --query "Stacks[0].Outputs[?OutputKey=='$3'].OutputValue" | tr -d '\r'; }
api=$(output us-east-1 Amends Url) app=$(output us-east-2 AmendsSite SiteId) url=$(output us-east-2 AmendsSite SiteUrl)
export AWS_REGION=us-east-2 AWS_DEFAULT_REGION=us-east-2

cd web
pnpm install --frozen-lockfile --silent
pnpm check
built=node_modules/.site # not web/dist, which belongs to the copy that the API serves
VITE_API=$api pnpm exec vite build --outDir "$built" --emptyOutDir --logLevel warn
rm -f "$built.zip"
python -c "import shutil, sys; shutil.make_archive(sys.argv[1], 'zip', sys.argv[1])" "$built"

# The same headers as in amends/api/app.py. The page may talk to itself and to our API, and to nobody else.
aws amplify update-app --app-id "$app" --query app.name --output text --custom-headers "customHeaders:
  - pattern: '**/*'
    headers:
      - key: Content-Security-Policy
        value: \"default-src 'self'; connect-src 'self' $api; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'\"
      - key: X-Content-Type-Options
        value: nosniff
      - key: Referrer-Policy
        value: no-referrer
      - key: Strict-Transport-Security
        value: max-age=31536000
  - pattern: '/assets/**'
    headers:
      - key: Cache-Control
        value: public, max-age=31536000, immutable
"

read -r job upload < <(aws amplify create-deployment --app-id "$app" --branch-name main \
  --query "[jobId, zipUploadUrl]" --output text | tr -d '\r')
curl -fsS -T "$built.zip" -H "content-type: application/zip" "$upload"
aws amplify start-deployment --app-id "$app" --branch-name main --job-id "$job" --query jobSummary.status --output text
for _ in $(seq 60); do
  state=$(aws amplify get-job --app-id "$app" --branch-name main --job-id "$job" --query job.summary.status --output text | tr -d '\r')
  case $state in SUCCEED) echo "live: $url"; exit 0 ;; FAILED | CANCELLED) echo "publishing $state"; exit 1 ;; esac
  sleep 2
done
echo "publishing takes too long"; exit 1
