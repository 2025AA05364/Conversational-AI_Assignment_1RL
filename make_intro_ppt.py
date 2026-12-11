"""Generate ServiceMate introduction slides (intro_presentation.pptx)."""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
import sys

BG      = RGBColor(0x0E, 0x17, 0x2B)   # dark navy
ACCENT  = RGBColor(0x4A, 0x9E, 0xFF)   # blue
WHITE   = RGBColor(0xFF, 0xFF, 0xFF)
LIGHT   = RGBColor(0xCC, 0xDD, 0xFF)
GREY    = RGBColor(0x88, 0x99, 0xBB)

W, H = Inches(13.33), Inches(7.5)      # 16:9


def new_prs():
    prs = Presentation()
    prs.slide_width  = W
    prs.slide_height = H
    return prs


def blank_slide(prs):
    layout = prs.slide_layouts[6]       # completely blank
    return prs.slides.add_slide(layout)


def bg(slide):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = BG


def add_text(slide, text, left, top, width, height, *,
             size=24, bold=False, color=WHITE, align=PP_ALIGN.LEFT, wrap=True):
    tf = slide.shapes.add_textbox(
        Inches(left), Inches(top), Inches(width), Inches(height)
    ).text_frame
    tf.word_wrap = wrap
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return tf


def add_rect(slide, left, top, width, height, color):
    shape = slide.shapes.add_shape(
        1,                              # MSO_SHAPE_TYPE.RECTANGLE
        Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    return shape


# ── Slide 1: Title ──────────────────────────────────────────────────────────
def slide_title(prs):
    s = blank_slide(prs); bg(s)
    add_rect(s, 0, 0, 13.33, 0.07, ACCENT)        # top rule
    add_rect(s, 0, 7.43, 13.33, 0.07, ACCENT)     # bottom rule

    add_text(s, "ServiceMate", 1.2, 1.4, 11, 1.4,
             size=52, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
    add_text(s, "Office Facilities Conversational Agent",
             1.2, 2.9, 11, 0.8,
             size=24, color=LIGHT, align=PP_ALIGN.CENTER)

    add_rect(s, 5.0, 3.85, 3.33, 0.04, ACCENT)    # divider

    add_text(s, "Group 110  |  V03  |  AIMLCZG521",
             1.2, 4.1, 11, 0.6,
             size=18, color=GREY, align=PP_ALIGN.CENTER)
    add_text(s,
             "Dinesh B M   ·   Twinkle Jhamb   ·   Mohammed Nihal Shareef   ·   Mohit Gupta",
             1.2, 4.75, 11, 0.6,
             size=16, color=GREY, align=PP_ALIGN.CENTER)


# ── Slide 2: Problem Statement ───────────────────────────────────────────────
def slide_problem(prs):
    s = blank_slide(prs); bg(s)
    add_rect(s, 0, 0, 13.33, 0.07, ACCENT)

    add_text(s, "Problem", 0.5, 0.25, 12, 0.7,
             size=11, color=ACCENT, bold=True)
    add_text(s, "Office Facilities Management is Broken",
             0.5, 0.65, 12.3, 1.0,
             size=32, bold=True, color=WHITE)

    bullets = [
        ("Shared calendar", "Room availability requires checking multiple tools and email threads"),
        ("No memory",       "Staff repeat their preferences every session — no personalization"),
        ("Approval gaps",   "Bookings go through without explicit user confirmation"),
        ("Family account",  "V03 challenge: two members share one account — data must stay scoped"),
    ]
    for i, (label, detail) in enumerate(bullets):
        y = 1.9 + i * 1.1
        add_rect(s, 0.5, y, 0.06, 0.55, ACCENT)
        add_text(s, label, 0.75, y, 2.8, 0.4, size=15, bold=True, color=ACCENT)
        add_text(s, detail, 0.75, y + 0.32, 11.5, 0.5, size=14, color=LIGHT)


# ── Slide 3: Solution Overview ────────────────────────────────────────────────
def slide_solution(prs):
    s = blank_slide(prs); bg(s)
    add_rect(s, 0, 0, 13.33, 0.07, ACCENT)

    add_text(s, "Solution", 0.5, 0.25, 12, 0.7,
             size=11, color=ACCENT, bold=True)
    add_text(s, "ServiceMate — Conversational Facilities Desk",
             0.5, 0.65, 12.3, 1.0,
             size=30, bold=True, color=WHITE)

    cards = [
        ("Natural Language",   "Ask in plain English — no forms, no calendar UIs"),
        ("ReAct Agent Loop",   "Think → Act → Observe per turn; tool calls grounded in plan"),
        ("Confirm Before Write","Every booking, cancel and ticket requires explicit Yes"),
        ("Scoped Memory",      "Private preferences stay private; shared facts sync across members"),
    ]
    for i, (title, body) in enumerate(cards):
        col = i % 2
        row = i // 2
        x = 0.5 + col * 6.5
        y = 1.95 + row * 2.3
        add_rect(s, x, y, 6.1, 1.9, RGBColor(0x14, 0x20, 0x3A))
        add_text(s, title, x + 0.2, y + 0.15, 5.7, 0.5,
                 size=16, bold=True, color=ACCENT)
        add_text(s, body,  x + 0.2, y + 0.65, 5.7, 0.9,
                 size=14, color=LIGHT)


# ── Slide 4: Architecture ─────────────────────────────────────────────────────
def slide_arch(prs):
    s = blank_slide(prs); bg(s)
    add_rect(s, 0, 0, 13.33, 0.07, ACCENT)

    add_text(s, "Architecture", 0.5, 0.25, 12, 0.7,
             size=11, color=ACCENT, bold=True)
    add_text(s, "6-Layer Stack",
             0.5, 0.65, 12, 0.8,
             size=30, bold=True, color=WHITE)

    layers = [
        ("Presentation",   "streamlit_app.py · app.py",             ACCENT),
        ("Agent Core",     "agent.py · _react_loop() · pending.py", RGBColor(0x38,0x8E,0xE0)),
        ("LLM Layer",      "mock_brain.py · groq adapter · gemini adapter",
                                                                     RGBColor(0x2C,0x7A,0xC0)),
        ("Tools",          "tools/facilities.py — 6 functions → ToolResult",
                                                                     RGBColor(0x20,0x65,0xA0)),
        ("Persistence",    "SQLite · db/database.py · memory/store.py",
                                                                     RGBColor(0x14,0x50,0x80)),
        ("Evidence",       "scripts/assignment_eval.py — 30-case benchmark",
                                                                     RGBColor(0x0C,0x40,0x65)),
    ]
    for i, (name, detail, color) in enumerate(layers):
        y = 1.6 + i * 0.87
        add_rect(s, 0.5, y, 12.3, 0.78, color)
        add_text(s, name,   0.7,  y + 0.1, 2.5, 0.5, size=14, bold=True, color=WHITE)
        add_text(s, detail, 3.3,  y + 0.1, 9.3, 0.5, size=13, color=LIGHT)


# ── Slide 5: Demo Agenda ──────────────────────────────────────────────────────
def slide_agenda(prs):
    s = blank_slide(prs); bg(s)
    add_rect(s, 0, 0, 13.33, 0.07, ACCENT)

    add_text(s, "Demo", 0.5, 0.25, 12, 0.7,
             size=11, color=ACCENT, bold=True)
    add_text(s, "16-Minute Demo Agenda",
             0.5, 0.65, 12, 0.8,
             size=30, bold=True, color=WHITE)

    segments = [
        ("0:00–1:00",   "Dinesh",  "Launch · Introduction"),
        ("1:00–4:30",   "Dinesh",  "Tasks 1 & 2 — Architecture, Prompts, NLU, Structured Output"),
        ("4:30–8:00",   "Twinkle", "Tasks 1, 3 & 6 — ReAct Loop, Booking, Modification, Restart"),
        ("8:00–11:30",  "Nihal",   "Task 4 & V03 — Scoped Memory, LTM Accuracy, Isolation"),
        ("11:30–15:00", "Mohit",   "Tasks 5 & 7 — Benchmark 30/30, Live Models, Cost Analysis"),
        ("15:00–16:00", "All",     "Git log · Tag · Closing"),
    ]
    for i, (time, member, tasks) in enumerate(segments):
        y = 1.75 + i * 0.87
        add_rect(s, 0.5, y, 1.9, 0.72, RGBColor(0x14,0x20,0x3A))
        add_text(s, time, 0.55, y + 0.14, 1.8, 0.4, size=13, bold=True, color=ACCENT)

        col = RGBColor(0xFF,0xCC,0x44) if member == "Dinesh" else LIGHT
        add_text(s, member, 2.55, y + 0.14, 1.8, 0.4, size=13, bold=True, color=col)
        add_text(s, tasks,  4.3,  y + 0.14, 8.8, 0.4, size=13, color=LIGHT)


# ── Build ─────────────────────────────────────────────────────────────────────
prs = new_prs()
slide_title(prs)
slide_problem(prs)
slide_solution(prs)
slide_arch(prs)
slide_agenda(prs)

out = "intro_presentation.pptx"
prs.save(out)
print(f"Saved: {out}  ({len(prs.slides)} slides)")
