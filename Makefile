.PHONY: demo test bench deploy
demo:    ; docker compose --profile demo up --build
test:    ; docker compose up -d --wait db && uv run pytest -q -n 4
bench:   ; uv run python -m bench.report
deploy:  ; bash scripts/deploy.sh
