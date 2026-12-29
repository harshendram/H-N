"""Stop the whole worker container on AWS in the middle of a recall, and check that the result survives.

    python scripts/kill_worker.py URL CLUSTER WORKER_SERVICE ["more than 5 hours"]

The button on the page stops only one slot of the worker. This stops the real thing. It needs AWS access.
"""

import json
import subprocess
import sys
import time

import httpx


def aws(*args: str) -> dict:
    done = subprocess.run(["aws", "ecs", *args, "--output", "json"], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def main(url: str, cluster: str, service: str, new: str = "more than 5 hours") -> None:
    site = httpx.Client(base_url=url, timeout=30)
    rules = site.get("/api/worlds/airline/sources").json()
    (rule,) = (s for s in rules if s["id"] == "policy/expenses")
    ask = {
        "world": "airline",
        "source_id": rule["id"],
        "body": rule["body"].replace("more than 4 hours", new, 1),
        "people": 20,
    }
    assert ask["body"] != rule["body"]

    def finish(recall: str) -> dict:
        while (state := site.get(f"/api/recalls/{recall}").json())["status"] not in ("review", "failed"):
            time.sleep(2)
        assert state["status"] == "review", state["error"]
        return state

    (task,) = aws("list-tasks", "--cluster", cluster, "--service-name", service)["taskArns"]
    began = time.monotonic()
    recall = site.post("/api/recalls", json=ask).raise_for_status().json()["id"]
    while (state := site.get(f"/api/recalls/{recall}").json())["asked"] < 25:
        assert state["status"] in ("queued", "running"), "finished before it could be killed: use a new edit"
        time.sleep(1)
    aws("stop-task", "--cluster", cluster, "--task", task, "--reason", "crash test")
    print(f"{recall}: container stopped after {time.monotonic() - began:.0f}s and {state['asked']} answers", flush=True)
    crashed = finish(recall)
    print(f"finished after {time.monotonic() - began:.0f}s, attempts {crashed['attempts']}, {crashed['stats']}")
    assert crashed["attempts"] == 2
    calm = finish(site.post("/api/recalls", json=ask).raise_for_status().json()["id"])
    keys = ("reached_decisions", "verdicts", "people_owed", "owed", "needs_person")
    assert [calm["stats"][k] for k in keys] == [crashed["stats"][k] for k in keys], calm["stats"]
    groups = [site.get(f"/api/recalls/{i}/remedies").json()["groups"] for i in (recall, calm["id"])]
    assert groups[0] == groups[1]
    print("ok: the same people and the same amounts as without a crash")


if __name__ == "__main__":
    main(*sys.argv[1:])
