#!/usr/bin/env python3
# Copyright 2026 Saeed Yari
# SPDX-License-Identifier: Apache-2.0
"""Render docs/demo.gif, the quick tour at the top of the README (connect, look up, consent, transfers, compare).

Usage, from the repository root:  uv run python scripts/make_demo_gif.py [out.gif] [frames_dir]
Needs Pillow (dev extra) and the DejaVu Sans Mono font. Rerun it whenever registry values, tool counts or setup
commands shown in the tour change. Every value shown comes from a real tool call at render time.
Pass frames_dir to also save the last frame of each scene as PNG for a visual check.
"""

import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

from privacy_mcp import server
from privacy_mcp.registry import get_registry

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/demo.gif")
FRAMES_DIR = Path(sys.argv[2]) if len(sys.argv) > 2 else None

W, H, PAD, TOP, LH, SIZE, BORDER = 960, 560, 22, 96, 22, 15, 2
FONT_DIR = "/usr/share/fonts/truetype/dejavu/"
if not Path(FONT_DIR + "DejaVuSansMono.ttf").is_file():
    sys.exit(f"DejaVu Sans Mono not found in {FONT_DIR}. Install it (e.g. fonts-dejavu) or edit FONT_DIR.")
FONT = ImageFont.truetype(FONT_DIR + "DejaVuSansMono.ttf", SIZE)
BOLD = ImageFont.truetype(FONT_DIR + "DejaVuSansMono-Bold.ttf", SIZE)
BIG = ImageFont.truetype(FONT_DIR + "DejaVuSansMono-Bold.ttf", 22)
CW = FONT.getlength("M")
COLS = int((W - 2 * PAD) / CW)
ROWS = (H - TOP - 12) // LH

C = {"bg": "#0d1117", "bar": "#161b22", "line": "#30363d", "border": "#484f58", "fg": "#c9d1d9", "dim": "#8b949e",
     "white": "#f0f6fc", "green": "#3fb950", "yellow": "#d29922", "orange": "#f0883e", "red": "#f85149",
     "blue": "#58a6ff", "purple": "#bc8cff", "cyan": "#39c5cf"}
RISK = {"high": "red", "medium": "yellow", "low": "green"}
STATUS = {"adequate": "green", "conditional": "cyan", "restricted": "yellow", "prohibited": "red"}

frames: list[Image.Image] = []
durations: list[int] = []
keyframes: list[int] = []
state = {"step": "", "title": "", "lines": [], "cursor": False}


def render() -> Image.Image:
    im = Image.new("RGB", (W, H), C["bg"])
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 36], fill=C["bar"])
    for i, col in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")):
        d.ellipse([16 + i * 20, 12, 28 + i * 20, 24], fill=col)
    title = "privacy-mcp · quick tour"
    d.text(((W - FONT.getlength(title)) / 2, 9), title, font=FONT, fill=C["dim"])
    if state["step"]:
        pill_w = BOLD.getlength(state["step"]) + 20
        d.rounded_rectangle([PAD, 50, PAD + pill_w, 78], radius=8, fill=C["blue"])
        d.text((PAD + 10, 54), state["step"], font=BOLD, fill=C["bg"])
        d.text((PAD + pill_w + 14, 54), state["title"], font=BOLD, fill=C["white"])
        d.line([PAD, 86, W - PAD, 86], fill=C["line"])
    for row, segments in enumerate(state["lines"][-ROWS:]):
        x, y = PAD, TOP + row * LH
        for text, color, bold in segments:
            d.text((x, y), text, font=BOLD if bold else FONT, fill=C[color])
            x += len(text) * CW
        if state["cursor"] and row == len(state["lines"][-ROWS:]) - 1:
            d.rectangle([x + 1, y + 2, x + CW - 1, y + LH - 4], fill=C["fg"])
    # Frame around the content area so the dark image has an edge on dark pages: top edge under the title bar.
    for box in ([0, 36, W - 1, 36 + BORDER - 1], [0, 36, BORDER - 1, H - 1], [W - BORDER, 36, W - 1, H - 1],
                [0, H - BORDER, W - 1, H - 1]):
        d.rectangle(box, fill=C["border"])
    return im


def frame(ms: int, key: bool = False) -> None:
    frames.append(render())
    durations.append(ms)
    if key:
        keyframes.append(len(frames) - 1)


def seg(text: str, color: str = "fg", bold: bool = False) -> tuple:
    return (text, color, bold)


def out(*segments, ms: int = 110) -> None:
    line = [s if isinstance(s, tuple) else seg(s) for s in segments]
    assert sum(len(s[0]) for s in line) <= COLS, f"line too long: {''.join(s[0] for s in line)}"
    state["lines"].append(line)
    frame(ms)


def typed(prefix: list[tuple], text: str, color: str = "white", step: int = 3, after: int = 350) -> None:
    assert sum(len(s[0]) for s in prefix) + len(text) <= COLS, f"line too long: {text}"
    state["lines"].append(list(prefix))
    state["cursor"] = True
    for i in range(step, len(text) + step, step):
        state["lines"][-1] = [*prefix, seg(text[:i], color)]
        frame(40)
    state["cursor"] = False
    frame(after)


def cmd(text: str) -> None:
    typed([seg("$ ", "green", True)], text)


def you(text: str) -> None:
    typed([seg("You  ", "purple", True)], text, step=4, after=450)


def tool(name: str, args: str = "", note: str = "") -> None:
    out(seg("  ● ", "blue"), seg(name, "blue", True), seg(args, "dim"), seg(note, "dim"), ms=260)


def scene(step: str, title: str) -> None:
    state.update(step=step, title=title, lines=[], cursor=False)
    frame(500)


def hold(ms: int = 2000) -> None:
    frame(ms, key=True)



def short(text, n: int) -> str:
    text = str(text)
    return text if len(text) <= n else text[: n - 1] + "…"


def period(p) -> str:
    """A deadline as the law states it: {"value": 3, "unit": "business days"} -> '3 business days'."""
    return "no fixed deadline" if not p or p.get("value") is None else f"{p['value']} {p['unit']}"


def kv(key: str, value, color: str = "white", ms: int = 130) -> None:
    out(seg("      " + key.ljust(16), "dim"), seg(short(value, COLS - 22), color, True), ms=ms)


def flags(c: dict) -> None:
    def flag(name, v):
        return [seg(f"{name} ", "dim"), seg(str(v).lower().ljust(7), "green" if v else "dim", True)]
    out(seg("      "), *flag("opt_in_required", c["opt_in_required"]),
        *flag("opt_out_link_required", c["opt_out_link_required"]), *flag("honor_gpc_signal", c["honor_gpc_signal"]),
        ms=200)


def strictest(label: str, item: dict, fmt=str) -> None:
    text = period(item) if "unit" in item else fmt(item["value"])  # a deadline carries its own unit
    out(seg("      " + label.ljust(16), "dim"), seg(text.ljust(16), "white", True),
        seg("set by " + ", ".join(item["from"]), "purple"), ms=160)


# ------------------------------------------------------------------ live data (real tool calls)
reg = get_registry()
br = server.get_jurisdiction_compliance("BR")["jurisdiction"]
us = server.get_jurisdiction_compliance("US")
assert us["needs_subnational_resolution"], us
ads_ca = server.get_consent_requirements("US-CA", "advertising")
ads_de = server.get_consent_requirements("DE", "advertising")
ai_gb = server.get_consent_requirements("GB", "ai_training")
TRANSFERS = [("GB", "US", "standard"), ("FR", "IN", "standard"), ("CN", "US", "standard"),
             ("US-CA", "CN", "sensitive")]
transfers = [json.loads(server.evaluate_cross_border_transfer(*t, detail=True)) for t in TRANSFERS]
LAUNCH = ["GB", "EU", "US-CA", "BR"]
launch = server.compare_jurisdictions(LAUNCH)["strictest"]
mx = server.get_jurisdiction_compliance("MX")
assert mx["routing"]["fallback_applied"], mx

# ------------------------------------------------------------------ scenes
scene("1/4", "Install and connect: the registry is bundled")
out(seg(f"# You need uv. {len(reg.records)} jurisdictions ship with the server: nothing to download or build.", "dim"),
    ms=900)
out(seg("# Claude Code:", "dim"), ms=300)
cmd("claude mcp add privacy -- uvx mcp-server-privacy-compliance-assistant")
out("")
out(seg("# Claude Desktop, Cursor, VS Code: add it to the MCP config (ready-made files in examples/)", "dim"), ms=500)
for line in ('{', '  "mcpServers": {', '    "privacy": {', '      "command": "uvx",',
             '      "args": ["mcp-server-privacy-compliance-assistant"]', '    }', '  }', '}'):
    out(seg(line, "cyan"), ms=70)
out("")
out(seg(f"privacy-mcp: loaded {len(reg.records)} jurisdictions (registry {reg.meta['schema_version']}, updated "
        f"{reg.meta['last_updated']})", "dim"), ms=300)
out(seg("✓ ", "green", True), seg("5 tools · 1 resource", "white", True),
    "  over stdio, read-only, offline, every answer advisory_only", ms=1100)
hold(2600)

scene("2/4", "Look up what a law requires, from the registry, not memory")
you("We launch in Brazil next month. What do we owe users if we're breached?")
tool("get_jurisdiction_compliance", '("BR")')
kv("framework", br["framework"])
kv("regulator", br["regulator"])
kv("DSAR deadline", period(br["dsar_deadline"]), "yellow")
kv("breach window", period(br["breach_deadline"]), "yellow")
kv("max penalty", br["max_penalty"], "orange")
kv("source", br["source_url"], "blue", ms=900)
out("")
you("And in the United States?")
tool("get_jurisdiction_compliance", '("US")')
head = f"{len(us['options'])} state laws: "
out(seg("      needs_subnational_resolution ", "yellow", True),
    seg(head + short(", ".join(us["options"]), COLS - 35 - len(head)), "fg"), ms=300)
out(seg("      the assistant asks which state; US-FEDERAL covers HIPAA, COPPA and GLBA", "dim"), ms=300)
hold(2800)

scene("3/4", "Consent banners: opt-in, opt-out links and GPC")
you("We're adding an ad pixel. What do California and Germany need?")
tool("get_consent_requirements", '("US-CA", "advertising")')
flags(ads_ca)
for control in ads_ca["mandatory_ui_controls"][:2]:
    out(seg("      UI control  ", "dim"), seg(short(control, COLS - 20), "white"), ms=160)
tool("get_consent_requirements", '("DE", "advertising")')
flags(ads_de)
out(seg("      banner      ", "dim"), seg(short(ads_de["banner_elements"][0], COLS - 20), "white"), ms=500)
out("")
you("Can we train our model on UK users' chats?")
tool("get_consent_requirements", '("GB", "ai_training")')
flags(ai_gb)
hold(2800)

scene("4/4", "Cross-border transfers and a global launch")
you("Where can our user data go?")
tool("evaluate_cross_border_transfer", "  four transfers")
out(seg("      " + "route".ljust(21) + "status".ljust(13) + "risk".ljust(8) + "first mechanism", "dim"), ms=200)
for (o, d, cat), t in zip(TRANSFERS, transfers):
    route = f"{o} → {d}" + (" (sens.)" if cat != "standard" else "")
    mech = t["required_mechanisms"][0] if t["required_mechanisms"] else ("—" if t["adequacy_status"] != "prohibited"
                                                                         else "do not transfer")
    out(seg("      " + route.ljust(21), "white", True), seg(t["adequacy_status"].ljust(13), STATUS[t["adequacy_status"]], True),
        seg(t["risk_level"].ljust(8), RISK[t["risk_level"]]), seg(short(mech, COLS - 48), "fg"), ms=220)
out("")
you("We launch in the UK, EU, California and Brazil. What's the strictest bar?")
tool("compare_jurisdictions", f"({LAUNCH})".replace("'", '"'))
strictest("consent", launch["consent_model"])
strictest("DSAR deadline", launch["dsar_deadline"])
strictest("breach window", launch["breach_deadline"])
strictest("children under", launch["children_age_threshold"])
strictest("honor GPC", launch["honor_gpc_signal"], lambda v: str(v).lower())
hold(3400)

# end card
state.update(step="", title="", lines=[], cursor=False)
card = render()
d = ImageDraw.Draw(card)
rows = [("mcp-server-privacy-compliance-assistant", BIG, "white"),
        ("", FONT, "fg"),
        (f"{len(reg.records)} jurisdictions · GDPR, UK GDPR, CCPA/CPRA, LGPD, PIPL, DPDP, US states", FONT, "fg"),
        ("Deadlines, consent, transfers: resolved from a sourced registry", FONT, "fg"),
        ("Every record cites its official source and last-verified date", FONT, "fg"),
        ("", FONT, "fg"),
        ("Independent community tool. Operational guidance, not legal advice.", FONT, "dim"),
        ("", FONT, "fg"),
        ("github.com/itssaeedyari/mcp-server-privacy-compliance-assistant", BOLD, "blue")]
y = 150
for text, font, color in rows:
    d.text(((W - font.getlength(text)) / 2, y), text, font=font, fill=C[color])
    y += 40 if font is BIG else 30
frames.append(card)
durations.append(4500)
keyframes.append(len(frames) - 1)

# ------------------------------------------------------------------ encode with one shared palette
sample = Image.new("RGB", (W, H * len(keyframes)))
for i, k in enumerate(keyframes):
    sample.paste(frames[k], (0, i * H))
# MAXCOVERAGE keeps accent colors that cover few pixels (the purple "You", yellow notes); median cut drops them.
palette = sample.quantize(colors=255, method=Image.Quantize.MAXCOVERAGE, dither=Image.Dither.NONE)
encoded = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
worst = max(max(ch.getextrema()[1] for ch in ImageChops.difference(encoded[k].convert("RGB"), frames[k]).split())
            for k in keyframes)
print(f"worst palette error on key frames: {worst}/255 per channel")
OUT.parent.mkdir(parents=True, exist_ok=True)
encoded[0].save(OUT, save_all=True, append_images=encoded[1:], duration=durations, loop=0, disposal=1)
if FRAMES_DIR:
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    for i, k in enumerate(keyframes, 1):
        frames[k].save(FRAMES_DIR / f"scene{i}.png")
print(f"{OUT}: {len(frames)} frames, {sum(durations) / 1000:.1f}s, {OUT.stat().st_size / 1024:.0f} KB, "
      f"{COLS} cols x {ROWS} rows")
