"""The drawings of the system. What they say was read from the code: infra/app.ts, amends/worker.py, amends/crew.py, amends/schema.sql."""

from draw import (
    BLUE,
    CREAM,
    GOLD,
    HAIR,
    INK,
    MIST,
    ORANGE,
    PAPER,
    PETROL,
    PETROL2,
    SAME,
    SOFT,
    WHITE,
    badge,
    dot,
    face,
    hair,
    lines,
    logo,
    path,
    rect,
    svg,
    text,
    way,
    wide,
)  # fmt: skip


def _card(x, y, w, h, title, sub, icon=None, who=None, r=6, stroke=HAIR, fill=WHITE, size=20, step=7.9) -> str:
    left = x + 7 + (size + 6 if icon or who else 0)
    out = rect(x, y, w, h, fill, r, stroke)
    if icon:
        out += logo(icon, x + 7, y + 7, size)
    if who:
        out += face(x + 7 + size / 2, y + 7 + size / 2, who, size)
    return out + text(left, y + 14.6, title, 7.9, INK, 680) + lines(left, y + 23.6, sub, 6.5, step, fill=SOFT)


def architecture(numbers: bool = True) -> str:
    """The whole system on one page. People at the top, data at the bottom, providers outside AWS on the right."""
    o = []
    # Frames
    o.append(rect(0, 56, 388, 342, "#fbf7ee", 9, "#cfd8d6", 0.8))
    o.append(logo("aws-cloud", 0, 56, 15) + text(20, 66.4, "AWS Cloud", 7.6, INK, 680))
    o.append(rect(60, 142, 320, 248, "#f3f8f8", 8, "#8C4FFF", 0.7, extra='stroke-opacity=".55"'))
    o.append(logo("aws-vpc", 60, 142, 13) + text(77, 151.6, "VPC in us-east-1, two zones", 6.8, INK, 640))
    # People and agents
    o.append(
        _card(
            60,
            0,
            128,
            40,
            "Other AI agents",
            ["Model Context Protocol (MCP)", "report and follow, never approve"],
            icon="mcp",
            size=17,
        )
    )
    o.append(
        _card(
            200,
            0,
            180,
            40,
            "People",
            ["report a mistake, look at the evidence,", "approve the exact list of payments"],
            who="person",
            size=18,
        )
    )
    # The edge
    o.append(
        _card(
            60,
            80,
            178,
            46,
            "Amazon API Gateway",
            ["the only public door to the API: HTTPS, CORS,", "throttling, and the visitor's real address"],
            icon="aws-api-gateway",
            size=24,
        )
    )
    o.append(
        _card(
            250,
            80,
            130,
            46,
            "AWS Amplify",
            ["the website, us-east-2:", "React, TypeScript, three.js"],
            icon="aws-amplify",
            size=24,
        )
    )
    # The API
    o.append(
        rect(70, 160, 122, 17, WHITE, 5, HAIR)
        + logo("aws-elastic-load-balancing", 73, 162, 13)
        + text(90, 171.2, "Load balancer, private", 6.8, INK, 620)
    )
    o.append(
        rect(70, 188, 122, 88, WHITE, 6, HAIR)
        + logo("aws-fargate", 77, 195, 20)
        + text(103, 203.2, "API service", 7.9, INK, 680)
        + text(103, 212, "ECS on Fargate", 6.5, SOFT)
    )
    o.append(
        lines(
            77,
            226,
            [
                "FastAPI on Python, and the MCP",
                "server at /mcp. It reads the ledger,",
                "queues work and records approvals.",
                "It never runs the recall engine.",
            ],
            6.5,
            8.2,
            fill=SOFT,
        )
    )
    o.append(
        logo("fastapi", 77, 261, 9)
        + logo("python", 90, 261, 9)
        + logo("mcp", 103, 261, 9)
        + logo("docker", 116, 261, 9)
    )
    # The worker
    o.append(
        rect(206, 160, 166, 116, WHITE, 6, HAIR)
        + logo("aws-fargate", 213, 167, 20)
        + text(239, 175.2, "Worker service", 7.9, INK, 680)
        + text(239, 184, "ECS on Fargate, Python", 6.5, SOFT)
    )
    for y, title, sub, who in (
        (193, "Recall engine", "4 slots: replay, exact test, verdict, remedy", "engine"),
        (220, "Recall crew", "4 slots: five agents with tools", "investigator"),
        (247, "Payments", "sends approved orders to the bank", "bank"),
    ):
        o.append(
            rect(212, y, 154, 24, MIST, 4.5)
            + face(223.5, y + 12, who, 14)
            + text(235, y + 10.4, title, 7.1, INK, 660)
            + text(235, y + 18.8, sub, 6.2, SOFT)
        )
    # The database
    o.append(rect(70, 298, 302, 84, WHITE, 6, HAIR) + logo("aws-rds", 77, 304, 18) + logo("postgresql", 100, 305.5, 14))
    o.append(
        text(119, 311, "Amazon RDS for PostgreSQL 16", 7.9, INK, 680)
        + text(119, 319.6, "private subnets, encrypted: the only place that holds state", 6.5, SOFT)
    )
    shelves = [("Ledger", "who read what"), ("Stored answers", "each bought once"), ("Job queue", "claims for 12 s"), ("Results", "verdict, evidence"),
               ("Crew log", "one line per step"), ("Outbox", "payment orders"), ("Rate limit", "shared by all"), ("Budget", "every call priced")]  # fmt: skip
    for i, (a, b) in enumerate(shelves):
        x, y = 77 + (i % 4) * 73, 327 + (i // 4) * 26
        o.append(
            rect(x, y, 69.5, 23, CREAM, 4) + text(x + 5, y + 9.8, a, 6.9, INK, 660) + text(x + 5, y + 18, b, 6.2, SOFT)
        )
    # Operations
    for i, (icon, a, b) in enumerate(
        [
            ("aws-cdk", "AWS CDK", "all of it is code"),
            ("aws-ecr", "Amazon ECR", "container image"),
            ("aws-secrets-manager", "Secrets Manager", "keys, passwords"),
            ("aws-cloudwatch", "CloudWatch", "logs, 2 weeks"),
        ]
    ):
        y = 150 + i * 58
        o.append(
            logo(icon, 19, y, 22)
            + text(30, y + 31, a, 6.1, INK, 640, "middle")
            + text(30, y + 38.6, b, 5.9, SOFT, 400, "middle")
        )
    o.append(
        logo("github-actions", 19, 1, 18)
        + text(28, 28, "GitHub Actions", 6.4, INK, 640, "middle")
        + text(28, 35.600, "tests every push", 5.9, SOFT, 400, "middle")
    )
    # Outside, right
    o.append(
        rect(406, 160, 87, 82, WHITE, 6, HAIR) + logo("azure-ai-foundry", 413, 167, 17) + logo("openai", 434, 168, 15)
    )
    o.append(
        text(413, 195, "Azure AI Foundry", 7.6, INK, 680)
        + lines(
            413,
            204.5,
            ["gpt-5.4-mini and gpt-5.4,", "answers held to a JSON", "schema (structured", "outputs)"],
            6.4,
            8,
            fill=SOFT,
        )
    )
    o.append(
        rect(406, 252, 87, 40, PAPER, 6, GOLD, 0.8, "3 2.4")
        + logo("adaption", 413, 258, 56, 10.4)
        + lines(413, 277.500, ["second provider: built in,", "ready to switch on"], 6.2, 7.6, fill=SOFT)
    )
    o.append(
        rect(406, 302, 87, 36, WHITE, 6, HAIR)
        + face(419, 315, "bank", 14)
        + text(430, 317.4, "Bank", 7.6, INK, 680)
        + text(413, 331, "simulated, own table", 6.2, SOFT)
    )
    o.append(
        rect(406, 348, 87, 42, WHITE, 6, HAIR)
        + face(419, 361, "data", 14)
        + text(430, 363.4, "Public data", 7.6, INK, 680)
        + lines(413, 376.500, ["US DOT flights and NVD", "scores, loaded once"], 6.2, 7.6, fill=SOFT)
    )
    # Ways
    o.append(way([(124, 40), (124, 80)]) + way([(217, 40), (217, 80)]) + way([(316, 40), (316, 80)]))
    o.append(way([(178, 126), (178, 160)]) + way([(131, 177), (131, 188)]))
    o.append(way([(131, 276), (131, 298)], both=True) + way([(289, 276), (289, 298)], both=True))
    o.append(
        way([(372, 200), (406, 200)], both=True)
        + way([(372, 232), (391, 232), (391, 270), (406, 270)], GOLD, dash="3 2.6")
    )
    o.append(way([(372, 259), (382, 259), (382, 320), (406, 320)]) + way([(406, 368), (372, 368)]))
    o.append(
        way([(192, 199), (199, 199), (199, 154), (438, 154), (438, 160)], sw=0.8)
        + text(289, 151, "on request: explain one case, write one letter", 5.9, SOFT, 400, "middle")
    )
    for x, y, k in (
        ((316, 60, 1), (217, 60, 2), (131, 287, 3), (289, 287, 4), (389, 200, 5), (382, 296, 6)) if numbers else ()
    ):
        o.append(badge(x, y, k))
    return svg(493, 400, *o, cls="architecture", label=(
        "Architecture of Amends. People and other AI agents reach Amazon API Gateway, the only public door to the API; the website comes from AWS "
        "Amplify. Behind a private load balancer, an API service and a worker service run on ECS Fargate. All state is in Amazon RDS for PostgreSQL: "
        "ledger, stored answers, job queue, results, crew log, payment outbox, rate limit and budget. The worker asks gpt-5.4-mini and gpt-5.4 on Azure "
        "AI Foundry. Adaption Labs is built in as a second provider, ready to be switched on. The bank is simulated."))  # fmt: skip


def crew() -> str:
    """Who hands what to whom. Round signs are agents, square steps are code."""
    o = [rect(0, 0, 493, 204, "#fbf7ee", 9)]
    # Investigator and its tools
    o.append(
        face(29, 72, "person", 24, GOLD)
        + text(29, 96, "A complaint", 7.2, INK, 660, "middle")
        + text(29, 104.400, "in plain words", 6.3, SOFT, 400, "middle")
    )
    o.append(
        rect(60, 14, 128, 122, WHITE, 7, HAIR)
        + face(77, 32, "investigator", 20)
        + text(92, 30, "Investigator", 8, INK, 680)
        + text(92, 38.600, "gpt-5.4, at most 10 turns", 6.3, SOFT)
    )
    tools = [
        ("search_documents", 0),
        ("read_document", 1),
        ("open_case", 0),
        ("find_cases", 1),
        ("try_edit", 0),
        ("propose", 1),
        ("decline", 0),
    ]
    y = 54
    for row in (tools[0:1] + tools[2:3], tools[1:2] + tools[3:4], tools[4:7]):
        x = 67
        for name, _ in row:
            w = len(name) * 3.42 + 8
            o.append(
                rect(x, y, w, 12, PETROL2 if name in ("propose", "decline") else MIST, 6)
                + text(x + w / 2, y + 8.4, name, 6.3, WHITE if name in ("propose", "decline") else INK, 520, "middle")
            )
            x += w + 3
        y += 15
    o.append(
        lines(67, 112, ["thinks, uses up to 3 tools at once,", "reads the results, thinks again"], 6.4, 8.2, fill=SOFT)
        + way([(172, 121), (181, 121), (181, 44), (173, 37)], SAME, 0.9, dash="2.4 2.2")
    )
    # The gate
    o.append(
        rect(218, 36, 60, 78, PETROL, 7)
        + face(248, 52, "code", 18, WHITE, PETROL)
        + text(248, 72, "Code checks", 7.2, WHITE, 680, "middle")
    )
    o.append(
        lines(
            248,
            81.500,
            ["edit fits once", "quote is real", "tried on a case"],
            6.3,
            8.2,
            fill="#d5e6e8",
            anchor="middle",
        )
    )
    # The engine
    o.append(
        rect(296, 36, 60, 78, PETROL, 7)
        + face(326, 52, "engine", 18, WHITE, PETROL)
        + text(326, 72, "Recall engine", 7.2, WHITE, 680, "middle")
    )
    o.append(
        lines(326, 81.500, ["replays every", "decision that", "was reached"], 6.3, 8.2, fill="#d5e6e8", anchor="middle")
    )
    # Three at once
    o.append(
        rect(378, 10, 108, 34, WHITE, 6, HAIR)
        + face(391, 27, "challenger", 17)
        + text(404, 23.500, "Challenger", 7.4, INK, 680)
        + lines(404, 31.600, ["doubts up to 3 results;", "each is replayed in full"], 6.1, 7.2, fill=SOFT)
    )
    o.append(
        rect(378, 54, 108, 34, WHITE, 6, HAIR)
        + face(391, 71, "examiner", 17)
        + text(404, 67.500, "Examiner", 7.4, INK, 680)
        + lines(404, 75.600, ["explains unclear cases,", "suggests no outcome"], 6.1, 7.2, fill=SOFT)
    )
    o.append(
        rect(378, 98, 108, 52, WHITE, 6, HAIR)
        + face(391, 111.500, "correspondent", 15)
        + text(403, 110, "Correspondent", 7.2, INK, 680)
        + text(403, 117.800, "writes, up to 3 drafts", 6.1, SOFT)
    )
    o.append(
        face(391, 137, "proofreader", 15)
        + text(403, 135.500, "Proofreader", 7.2, INK, 680)
        + text(403, 143.300, "sends them back", 6.1, SOFT)
        + way([(476, 113), (481, 113), (481, 135), (476, 135)], SAME, 0.9, r=4, both=True)
    )
    # Ways
    o.append(way([(43, 72), (60, 72)]) + way([(188, 72), (218, 72)]) + way([(278, 72), (296, 72)]))
    o.append(
        way([(218, 104), (188, 104)], GOLD)
        + text(203, 113, "refused,", 6, SOFT, 400, "middle")
        + text(203, 120, "and why", 6, SOFT, 400, "middle")
    )
    o.append(
        way([(356, 62), (366, 62), (366, 22), (378, 22)], both=True)
        + way([(356, 72), (378, 72)])
        + way([(356, 84), (366, 84), (366, 120), (378, 120)])
    )
    # The log and the person
    o.append(
        rect(60, 162, 310, 30, WHITE, 6, HAIR)
        + logo("postgresql", 68, 168, 17)
        + text(92, 174.500, "Crew log: trace, memory and checkpoint in one", 7.3, INK, 680)
    )
    o.append(
        text(
            92,
            184.300,
            "Every step is one line under a key that depends only on the work. After a crash, finished lines are skipped.",
            5.9,
            SOFT,
        )
    )
    for x, a in ((124, 136), (248, 114), (326, 114)):
        o.append(hair(x, a, x, 162, SAME, 0.8, "1.500 2.600"))
    o.append(
        way([(432, 150), (432, 162)])
        + rect(378, 162, 108, 30, CREAM, 6, GOLD, 0.8)
        + face(392, 177, "person", 17, GOLD)
        + text(405, 174.500, "A person decides", 7.3, INK, 680)
        + text(405, 183.500, "nothing is paid before", 6.2, SOFT)
    )
    return svg(493, 204, *o, label=(
        "The recall crew. A complaint goes to the Investigator, which has seven tools. Code checks its proposal: the edit fits exactly once, the quote is "
        "real, and it was tried on a case. The recall engine replays every reached decision. Then the Challenger, the Examiner, and the Correspondent with "
        "the Proofreader work at the same time. A person decides. Every step is one line in the crew log."))  # fmt: skip


def crash() -> str:
    """Two crashes, step by step. The times are the constants in amends/worker.py and amends/recall/payments.py."""
    o = [rect(0, 0, 493, 190, "#fbf7ee", 9)]
    # A recall
    o.append(text(12, 17, "A worker dies in the middle of a recall", 7.9, INK, 680))
    x0 = 76  # 12 seconds = 288 pt
    o.append(
        text(12, 38, "Worker slot A", 6.9, INK, 620)
        + text(12, 62, "Worker slot B", 6.9, INK, 620)
        + text(12, 84, "Stored answers", 6.9, INK, 620)
    )
    o.append(rect(x0, 30, 96, 12, PETROL, 3) + text(x0 + 6, 38.500, "asks and compares", 6.4, WHITE, 560))
    o.append(
        path(f"M{x0 + 99} 31l8 10m0-10l-8 10", "#b2331f", 1.7)
        + text(x0 + 112, 38.500, "stops at once and cleans up nothing", 6.4, SOFT)
    )
    lease = x0 + 104
    o.append(hair(lease, 44, lease, 72, SAME, 0.7, "2 2") + hair(lease + 144, 44, lease + 144, 72, SAME, 0.7, "2 2"))
    o.append(
        way([(lease + 2, 59), (lease + 142, 59)], SAME, 0.9, both=True)
        + text(lease + 72, 56, "its claim runs out after 12 seconds", 6.4, SOFT, 400, "middle")
    )
    o.append(
        rect(lease + 146, 54, 150, 12, PETROL, 3)
        + text(lease + 152, 62.500, "same recall from the top, same result", 6.4, WHITE, 560)
    )
    o.append(
        rect(x0, 78, lease - x0, 8, GOLD, 2)
        + rect(lease + 0, 78, 146, 8, "#ecd9ae", 0)
        + rect(lease + 146, 78, 60, 8, "#ecd9ae", 0)
        + rect(lease + 206, 78, 90, 8, GOLD, 2)
    )
    o.append(
        text(lease + 73, 84.200, "nothing is lost", 6.1, INK, 400, "middle")
        + way([(lease + 176, 78), (lease + 176, 67)], GOLD, 1)
        + text(lease + 146, 96, "read, not bought again", 6.1, SOFT)
        + text(lease + 252, 96, "only what is missing", 6.1, SOFT, 400, "middle")
    )
    o.append(hair(12, 105, 481, 105))
    # A payment
    o.append(text(12, 121, "A worker dies between the payment and its receipt", 7.9, INK, 680))
    steps = [("One transaction", ["approval and", "orders together"], PETROL), ("Order sent", ["key: recall", "and person"], PETROL), ("Bank pays", ["and keeps", "the key"], PETROL), ("Worker dies", ["nothing was", "noted down"], "#b2331f"),
             ("Order sent again", ["after 8 seconds,", "the same key"], PETROL), ("Bank ignores it", ["this key was", "paid already"], PETROL), ("Marked as paid", ["one person,", "one payment"], GOLD)]  # fmt: skip
    for i, (a, b, c) in enumerate(steps):
        x = 40 + i * 68.8
        if i:
            o.append(way([(x - 58, 138), (x - 10.500, 138)], SAME, 0.9))
        o.append(
            dot(x, 138, 7, c)
            + text(x, 140.700, i + 1, 7.2, WHITE, 700, "middle")
            + text(x, 156, a, 6.9, INK, 660, "middle")
            + lines(x, 165, b, 6.2, 7.8, fill=SOFT, anchor="middle")
        )
    return svg(493, 190, *o, label=(
        "Two crashes. When a worker dies in the middle of a recall, its claim runs out after 12 seconds and another slot runs the recall from the top with the "
        "stored answers. When a worker dies after the bank paid but before noting it, the order is sent again with the same key and the bank ignores it."))  # fmt: skip


def waves(steps: list[dict]) -> str:
    """The real records of one person: two claims, eight agent steps, and what the recall said about each."""
    names = {"reader": "Reader", "cause": "Cause Analyst", "adjudicator": "Adjudicator", "memory": "Memory Keeper"}
    words = {
        "changed": "changed",
        "carried": "note rewritten",
        "unaffected": "same result",
        "same_input": "nothing new",
        None: "not reached",
    }
    o = [rect(0, 0, 493, 186, "#fbf7ee", 9)]
    col = {"reader": 108, "cause": 204, "adjudicator": 300, "memory": 396}
    y0 = {"c247": 56, "c436": 130}
    find = {s["id"]: s for s in steps}
    colour = {"changed": BLUE, "carried": PETROL2, "unaffected": SAME, "same_input": SAME, None: "#d3dcdc"}
    o.append(
        rect(12, 43, 76, 34, "#fbdcd3", 6)
        + text(18, 56.500, "Ops bulletin 0719", 6.8, INK, 680)
        + text(18, 67, "the wrong document", 6.2, SOFT)
    )
    o.append(
        text(12, 128, "Later claim", 6.8, INK, 680)
        + text(12, 137, "a week later, another", 6.2, SOFT)
        + text(12, 144.500, "flight, no bulletin", 6.2, SOFT)
    )
    for case, y in y0.items():
        o.append(
            text(
                108,
                y - 34 if case == "c247" else y - 18,
                f"Claim {case}, {find[f'{case}/reader']['day']}",
                6.8,
                INK,
                660,
            )
        )
        for agent, x in col.items():
            s = find[f"{case}/{agent}"]
            v = s["verdict"]
            reached = v is not None
            o.append(rect(x, y - 13, 84, 34, WHITE, 6, colour[v] if reached else HAIR, 1.2 if v == "changed" else 0.8))
            o.append(
                dot(x + 9.500, y - 2.500, 3, colour[v])
                + text(x + 16, y, names[agent], 7.2, INK if reached else SOFT, 660)
                + text(x + 9, y + 12.500, words[v], 6.4, SOFT)
            )
            if reached:
                o.append(text(x + 77, y + 12.500, f"wave {s['wave']}", 6.2, SOFT, 400, "end"))
    # reads between steps of one claim
    for case, y in y0.items():
        hot = case == "c247"
        o.append(
            way([(288, y + 2), (300, y + 2)], BLUE if hot else SAME, 1.1)
            + way([(384, y + 2), (396, y + 2)], BLUE if hot else SAME, 1.1)
        )
        o.append(way([(150, y + 21), (150, y + 28), (342, y + 28), (342, y + 21)], "#b4c2c4", 0.8, r=5))
    o.append(way([(50, 43), (50, 31), (246, 31), (246, 43)], "#b2331f", 1.1))
    o.append(
        way([(438, 77), (438, 98), (330, 98), (330, 117)], ORANGE, 1.1)
        + text(338, 108, "the note that this claim left behind", 6.3, SOFT)
    )
    o.append(text(12, 176, "In this recall:", 6.4, SOFT))
    x = 60
    for c, name in (
        (BLUE, "changed and passed on"),
        (PETROL2, "free text, carried on and not compared"),
        (SAME, "same, the spread stops"),
        ("#d3dcdc", "not reached, costs nothing"),
    ):
        o.append(dot(x, 173.700, 3, c) + text(x + 6, 176, name, 6.4, SOFT))
        x += 6 + wide(name, 6.4) + 13
    return svg(493, 186, *o, label=(
        "The records of Samir Quintero. The wrong bulletin was read by the Cause Analyst of claim c247. The Cause Analyst and the Adjudicator changed, the note of "
        "the Memory Keeper was rewritten. The Adjudicator of the later claim c436 read that note and gave the same result, so the spread stopped."))  # fmt: skip
