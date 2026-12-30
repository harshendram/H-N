# Changelog

All notable changes, newest first. The project was built during the Zyrelyx Global AI Hackathon, so there are days and no version numbers yet.
Every commit is in the [history](https://github.com/harshendram/H-N/commits/main).

## 31 December 2026

### Added
- **The recall crew.** Report a mistake in plain words. Investigator, Challenger, Examiner, Correspondent and Proofreader take it to the
  point where a person decides. Every step is logged, survives a crash, and can be opened with its exact question
- A gate in code for every proposal: the edit fits once, the reason is a real quote, and it was tested on a past case
- A test of the Investigator on two sets of 24 complaints, with the right answers written first. After the first set, its
  instructions were changed: a plain statement by the reporter counts as a reason. On the second, unseen set it corrected 9 of 12 faults,
  proposed no wrong edit, and left all 12 groundless complaints alone
- MCP server with five tools, none of which can approve
- Adaption Labs as a second model provider, and training data from every finished recall. Built and tested against a local stand-in, switched off
- Six complete runs of the crew in the repository, among them an attack and a corrected score at the patch desk
- Phone layout, upright and sideways
- Three PDFs: architecture and setup summary, technical report, architecture poster. They take their numbers from the result files
- The film, and its full text
- Contributing guide, code of conduct, security page, third-party notices, citation file, and templates for issues and pull requests

### Changed
- One address for the website. The server behind it answers only the API and MCP
- New README, with an overview by the judging criteria and sections on memory, tool use, latency and what is new

### Fixed
- A stop signal that reached a worker slot while it was cleaning up could get lost, and the slot went on

### Removed
- The Scoper, an agent that only found a sentence. The Investigator replaces it

## 30 December 2026

### Added
- **The Recall House**, a building in 3D that shows every decision, both worlds, the verdicts, and the payments
- A full trace for every decision: what each agent read, both questions, every answer, tokens, time and cost
- A live picture of the architecture with numbers from the running system
- A guide who leads through one real case

### Changed
- The website is published with AWS Amplify

### Removed
- The baggage hall, the first 3D view

## 29 December 2026

### Added
- **The ledger and the recall engine**: replay in two worlds, exact permutation test, control of the false discovery rate, spread to later decisions
- The claims desk of an invented airline on real US flight data, and a patch desk on real corrections of the US National Vulnerability Database
- One net remedy per person, approval of the exact list, payments through a transactional outbox
- Buttons that stop the worker during a recall and during payments
- An audit with a random sample and an opponent
- A benchmark with five corrections, compared with simpler methods, and an offline check of the published results
- An attack test on the agent that reads passengers' messages
- `Desk`, so that another team of agents can be recorded, with a refund desk in one file as an example
- Deployment to AWS with CDK, a test on the real container, and a CSV report of every checked decision

### Fixed
- An answer keeps its place in the queue until it is saved, so a crash can lose at most 48
- A failed audit no longer undoes a finished recall
- Refusals by a model are stored like answers, so a repeated recall cannot come out differently
- Outside text can no longer close the tags that mark it as data
