## What changes, and why

<!-- One or two sentences. Link the issue if there is one. -->

## How I checked it

<!-- Commands and what they said. For a change on the site: a picture, on a wide screen and on a phone. -->

- [ ] `uv run ruff check . && uv run ruff format --check .`
- [ ] `uv run pytest -q -n 4`
- [ ] `cd web && pnpm build && pnpm test` (if the website changed)

## Rules that must still hold

- [ ] A recall gives the same result when it is run again or after a crash
- [ ] No agent got a tool that pays, approves, sets an amount or writes a record
- [ ] New outside text is quoted as data
- [ ] New numbers in the documents come from a file in the repository
- [ ] No key, no private data
