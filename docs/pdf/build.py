"""Build the three PDFs and the architecture picture of the README.

    uv run --with pypdf --with fonttools --with brotli python docs/pdf/build.py            # all of it
    ... python docs/pdf/build.py report                                                    # or summary, poster, picture

Pages are HTML in `src/`, printed by a headless Edge or Chrome. Whatever stands between {{ and }} is worked out here from the
committed result files, so no number is typed twice. The build stops if a page overflows, if the page count is wrong, or if a
link inside a document leads nowhere. `src/collect.py` fills `src/figures.json` and needs the database; this script does not.
"""

import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC, ROOT = HERE / "src", HERE.parents[1]
sys.path.insert(0, str(SRC))
sys.dont_write_bytecode = True

import charts  # noqa: E402
import diagrams  # noqa: E402
import draw  # noqa: E402

SITE, REPO = "https://main.d2pgnv4imf6l2c.amplifyapp.com", "https://github.com/harshendram/H-N"
TEAM = "Naomi, Harshendra M"
DOCS = {
    "summary": ("Amends_Architecture_and_Setup_Summary.pdf", "Architecture and Setup Summary", 9, (210, 297)),
    "report": ("Amends_Technical_Report.pdf", "Technical Report", 13, (210, 297)),
    "poster": ("Amends_Architecture_Poster.pdf", "Architecture Poster", 1, (594, 420)),
}
SUBJECT = "Amends: product recall for AI decisions. Zyrelyx Global AI Hackathon, December 2026."
KEYWORDS = (
    "multi-agent orchestration, AI agents, tool calling, structured outputs, guardrails, human in the loop, durable execution, idempotency, "
    "transactional outbox, provenance, counterfactual replay, exact permutation test, Benjamini-Hochberg false discovery rate, prompt injection, "
    "Model Context Protocol, MCP, FastAPI, PostgreSQL, AWS, Azure AI Foundry, Adaption Labs, Zyrelyx"
)
BROWSERS = ("msedge", "google-chrome", "chromium", "chrome", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
            "C:/Program Files/Google/Chrome/Application/chrome.exe", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")  # fmt: skip
FONT = ROOT / "web/node_modules/@fontsource-variable/archivo/files"
MARK = (
    '<svg viewBox="0 0 32 32" aria-hidden="true"><path fill="#0e5564" d="M16 3a6 6 0 0 0-6 6c0 3.4 2.6 5 2.6 8.5H9a4 4 0 0 0-4 4V24h22v-2.5a4 4 0 0 0-4-4h-3.6'
    'C19.4 14 22 12.4 22 9a6 6 0 0 0-6-6Z"/><path fill="#ee6a24" d="M6 27h20v2.5H6z"/></svg>'
)
MEASURE = """<script>addEventListener("load",async()=>{await document.fonts.ready;const out=[];
document.querySelectorAll(".page").forEach((p,i)=>{const b=p.getBoundingClientRect(),mm=b.width/WIDTH;let low=0,wide=0,who="";
p.querySelectorAll("*").forEach(e=>{if(e.closest(".foot,.top,.sky,.band,.strip,.small")||e.closest("svg")&&e.tagName!="svg")return;const r=e.getBoundingClientRect();
if(!r.width)return;if(r.bottom>low){low=r.bottom}if(r.right-b.left>wide){wide=r.right-b.left;who=e.tagName+"."+e.className}});
out.push([i+1,+((low-b.top)/mm).toFixed(1),+(wide/mm).toFixed(1),who])});
const gone=[...document.querySelectorAll('a[href^="#"]')].filter(a=>!document.getElementById(a.getAttribute("href").slice(1))).map(a=>a.getAttribute("href"));
const s=document.createElement("pre");s.id="measured";s.textContent=JSON.stringify({pages:out,gone,font:document.fonts.check('9pt "Archivo Variable"')});document.body.append(s)})</script>"""


def browser(*args: str) -> str:
    exe = next(
        (found for b in (os.environ.get("BROWSER_EXE", ""), *BROWSERS) if b and (found := shutil.which(b))), None
    )
    if exe is None:
        sys.exit("No Edge or Chrome found. Set BROWSER_EXE to its path.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        run = subprocess.run(
            [exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files", "--run-all-compositor-stages-before-draw",
             "--virtual-time-budget=8000", f"--user-data-dir={profile}", *args],
            capture_output=True, timeout=180,
        )  # fmt: skip
    return run.stdout.decode("utf-8", "replace")


def context() -> dict:
    results = charts.RESULTS
    by = {c["key"]: {**c, "m": {m["key"]: m for m in c["methods"]}} for c in results["corrections"]}
    return {
        "R": results, "F": charts.FIGURES, "C": by, "ALL": by["all"], "AMENDS": by["all"]["m"]["amends"], "ONCE": by["all"]["m"]["rerun_once"],
        "FULL": results["recalls"], "OUT": results["recalls"]["airline-outage"], "JUDGED": by["all"]["decisions"] - by["all"]["set_aside"], "TOOLUSE": charts.tool_use(), "RUN": charts.run_times(), "ORACLE": results["oracle"], "CREW": {c["key"]: c for c in results["crew"]}, "ALLSTATS": {c["key"]: c["stats"] for c in results["corrections"]},
        "LIVE": json.loads((SRC / "live.json").read_text(encoding="utf-8")), "SITE": SITE, "REPO": REPO, "MARK": MARK,
        "charts": charts, "diagrams": diagrams, "usd": charts.money, "logo": draw.logo_uri, "img": lambda name: (SRC / "img" / name).as_uri(),
        "face": lambda who, fill=draw.PETROL: f'<svg viewBox="0 0 18 18" aria-hidden="true">{draw.face(9, 9, who, 18, fill)}</svg>',
        "num": lambda x: f"{x:,}", "LOGLINES": len(next(r for r in charts.kept_runs() if r["id"] == "9352da6439fa")["log"]),
        "RUNS": ("no", "one", "two", "three", "four", "five", "six", "seven", "eight")[len(charts.kept_runs())], "PYTESTS": 158, "WEBTESTS": 9,  # pytest --collect-only; web/test/house.test.mjs
    }  # fmt: skip


def fill(source: str, names: dict) -> str:
    return re.sub(r"\{\{(.+?)\}\}", lambda m: str(eval(m[1].strip(), names)), source, flags=re.S)  # noqa: S307  our own files


def page_frame(name: str, title: str, body: str) -> str:
    """Add the head line and the foot line to every page, as on the website: our name left, the event and its partner right."""
    host = f'<span class="host"><b>Zyrelyx</b> Global AI Hackathon <i></i> Event partner <img src="{draw.logo_uri("adaption")}" alt="Adaption"></span>'
    top = f'<div class="top"><span class="brand">{MARK}Amends</span>{host}</div>'
    if name == "poster":
        return body
    parts, k = re.split(r'(<section class="page[^>]*>)', body), 0
    out = [parts[0]]
    for tag, rest in zip(parts[1::2], parts[2::2], strict=True):
        k += 1
        foot = "" if "cover" in tag else f'<div class="foot"><span>{title}</span><b>{k}</b></div>'
        sky = (
            f'<div class="sky" style="background-image:url({(SRC / "img/house.jpg").as_uri()})"></div>'
            if "photo" in tag
            else ""
        )
        out += [tag, sky, top, rest.replace("</section>", foot + "</section>", 1)]
    return "".join(out)


def fonts(work: Path) -> str:
    """Cut the variable font into the few styles that we use. A PDF can hold only fixed fonts properly."""
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont

    css = []
    for weight, width, style in [
        *((w, 100, "normal") for w in (400, 520, 620, 680)),
        (660, 108, "normal"),
        (720, 116, "normal"),
        (400, 100, "italic"),
        (640, 106, "italic"),
    ]:
        file = work / f"archivo-{weight}-{width}-{style}.ttf"
        if not file.exists():
            font = instantiateVariableFont(
                TTFont(FONT / f"archivo-latin-standard-{style}.woff2"), {"wght": weight, "wdth": width}, inplace=True
            )
            font.flavor = None
            for record in font["name"].names:  # one name for each cut, or the printer mixes them up
                if record.nameID in (1, 4, 6, 16):
                    record.string = f"Archivo{weight}w{width}{style}"
            font.save(file)
        css.append(
            f'@font-face{{font-family:"Archivo Variable";src:url({file.as_uri()});font-weight:{weight};font-stretch:{width}%;font-style:{style}}}'
        )
    return "".join(css)


def make(name: str, work: Path) -> None:
    file, title, pages, (w, h) = DOCS[name]
    names = context()
    body = page_frame(name, f"Amends: {title}", fill((SRC / f"{name}.html").read_text(encoding="utf-8"), names))
    css = (
        fonts(work)
        + (SRC / "style.css").read_text(encoding="utf-8")
        + (f"@page{{size:{w}mm {h}mm}}" if name == "poster" else "")
    )
    doc = (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Amends: {html.escape(title)}</title><meta name="author" content="{TEAM}">'
        f'<style>{css}</style><!--measure--></head><body class="{name}">{body}</body></html>'
    )
    source, probe = work / f"{name}.html", work / f"{name}-probe.html"
    source.write_text(doc, encoding="utf-8")
    probe.write_text(doc.replace("<!--measure-->", MEASURE.replace("WIDTH", str(w)), 1), encoding="utf-8")
    seen = re.search(
        r'<pre id="measured">(.*?)</pre>', browser("--window-size=1400,1000", "--dump-dom", probe.as_uri()), re.S
    )
    if not seen:
        sys.exit(f"{name}: could not measure the pages")
    found = json.loads(html.unescape(seen[1]))
    limit = h - (14.5 if name != "poster" else 22)
    bad = [f"page {k} reaches {low} mm of {limit}" for k, low, wide, _ in found["pages"] if low > limit]
    bad += [
        f"page {k}: {who} is {wide} mm wide"
        for k, _, wide, who in found["pages"]
        if wide > w - (17.5 if name != "poster" else 0) and k > 1
    ]
    bad += [f"dead link {g}" for g in found["gone"]] + ([] if found["font"] else ["the font did not load"])
    print(f"{name}: last line of each page at", ", ".join(f"{low:g}" for _, low, *_ in found["pages"]), "mm")
    out = HERE / file
    browser(f"--print-to-pdf={out}", "--no-pdf-header-footer", "--generate-pdf-document-outline", source.as_uri())
    bad += finish(out, title, pages)
    if bad:
        print("  PROBLEM: " + "\n  PROBLEM: ".join(bad))
        sys.exitcode = 1


def finish(out: Path, title: str, pages: int) -> list[str]:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(out))
    writer.add_metadata(
        {
            "/Title": f"Amends: {title}",
            "/Author": TEAM,
            "/Subject": SUBJECT,
            "/Keywords": KEYWORDS,
            "/Creator": "docs/pdf/build.py",
        }
    )
    writer.compress_identical_objects()
    writer.write(out)
    got = PdfReader(out)
    text = "\n".join(p.extract_text() for p in got.pages)
    links = {
        a.get_object()["/A"]["/URI"]
        for p in got.pages
        for a in p.get("/Annots", [])
        if "/A" in a.get_object() and "/URI" in a.get_object()["/A"]
    }
    print(f"  {out.name}: {len(got.pages)} pages, {out.stat().st_size / 1e6:.1f} MB, {len(links)} outside links")
    bad = [f"{len(got.pages)} pages instead of {pages}"] if len(got.pages) != pages else []
    for what in (r"execute-api", r"[\w.]+@[\w-]+\.\w+", r"\{\{|\}\}", r"\b\d{12}\b", r"undefined|NaN"):
        bad += [
            f"this must not be in the file: {hit!r}"
            for hit in re.findall(what, text + "\n" + "\n".join(map(str, links)))
        ]
    return bad


def picture(work: Path) -> None:
    """The architecture for the README, three times as sharp as on a normal screen."""
    source = work / "picture.html"
    source.write_text(
        f'<!doctype html><meta charset="utf-8"><style>{fonts(work)}'
        "body{margin:0;background:#fdfaf3}svg{display:block;position:absolute;left:28px;top:26px;width:1084px;height:auto}</style>"
        + diagrams.architecture(numbers=False), encoding="utf-8",
    )  # fmt: skip
    out = HERE.parent / "assets" / "architecture.png"
    browser("--window-size=1140,932", "--force-device-scale-factor=2.5", f"--screenshot={out}", source.as_uri())
    print(f"picture: {out.relative_to(ROOT)}, {out.stat().st_size / 1e3:.0f} KB")


if __name__ == "__main__":
    sys.exitcode = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        for wanted in sys.argv[1:] or [*DOCS, "picture"]:
            picture(Path(folder)) if wanted == "picture" else make(wanted, Path(folder))
    sys.exit(sys.exitcode)
