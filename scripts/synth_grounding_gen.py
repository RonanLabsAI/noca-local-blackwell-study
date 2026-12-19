#!/usr/bin/env python3
"""Disjoint synthetic Linux/Xfce desktop grounding generator (CPU, Pillow only).

Layouts, window titles, and widget labels are a closed invented vocabulary.
They are not paraphrases of OSWorld-Local or xlang-ai/OSWorld instructions.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 800
MIN_SIDE = 16

# Closed bank. Distinctive nouns do not occur in the frozen OSWorld-Local
# gui slice or the public OSWorld example instructions vendored here.
TITLES = (
    "Quarry Ledger",
    "Harbor Switchboard",
    "Kiln Folio",
    "Vellum Tray",
    "Orchard Mixer",
    "Silt Pinion",
    "Bramble Thistle",
    "Mica Cobalt",
)
TOOL_LABELS = (
    "Seal Batch",
    "Berth Tray",
    "Flip Marker",
    "Stow Slip",
    "Rake Bin",
    "Cull Shard",
)
CHECK_LABELS = (
    "Fern Lot",
    "Marigold Lot",
    "Cinder Lot",
    "Pebble Lot",
    "Lark Lot",
    "Nettle Lot",
)
RADIO_LABELS = (
    "Loam Glaze",
    "Bone Glaze",
    "Soot Glaze",
    "Sand Glaze",
)
TAB_LABELS = ("Intake", "Kiln", "Yard", "Crate")
MODAL_OK = ("Latch It", "Stow It", "Tack It")
MODAL_NO = ("Waive It", "Hush It")
TABLE_HEADERS = ("Slip", "Lot", "Grams", "Cask")
TABLE_LOTS = ("fern", "mica", "lark", "silt", "nettle", "cobble")

THEMES = {
    "dark": {
        "desk": (36, 40, 48),
        "panel": (24, 26, 32),
        "panel_fg": (210, 214, 220),
        "win": (48, 52, 60),
        "title": (32, 36, 44),
        "title_fg": (230, 232, 236),
        "fg": (226, 228, 232),
        "muted": (160, 166, 176),
        "line": (78, 84, 94),
        "btn": (70, 110, 150),
        "btn_fg": (255, 255, 255),
        "btn_on": (40, 160, 96),
        "cell": (58, 62, 72),
        "cell_on": (196, 140, 48),
        "modal": (62, 48, 40),
        "check": (230, 230, 230),
    },
    "light": {
        "desk": (214, 210, 200),
        "panel": (64, 78, 92),
        "panel_fg": (245, 246, 248),
        "win": (246, 244, 238),
        "title": (70, 96, 118),
        "title_fg": (255, 255, 255),
        "fg": (32, 34, 38),
        "muted": (90, 94, 100),
        "line": (180, 176, 166),
        "btn": (46, 96, 140),
        "btn_fg": (255, 255, 255),
        "btn_on": (22, 130, 78),
        "cell": (255, 255, 255),
        "cell_on": (232, 164, 48),
        "modal": (255, 248, 236),
        "check": (30, 30, 30),
    },
}


def _font(size: int) -> ImageFont.ImageFont:
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


FONT_SM = _font(13)
FONT_MD = _font(15)
FONT_LG = _font(16)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _clip_box(x1: int, y1: int, x2: int, y2: int) -> tuple[int, int, int, int]:
    x1 = max(0, min(W - MIN_SIDE, x1))
    y1 = max(0, min(H - MIN_SIDE, y1))
    x2 = max(x1 + MIN_SIDE, min(W, x2))
    y2 = max(y1 + MIN_SIDE, min(H, y2))
    return x1, y1, x2, y2


class Widget:
    def __init__(self, kind: str, label: str, box: tuple[int, int, int, int], role: str):
        self.kind = kind
        self.label = label
        self.box = box
        self.role = role

    def as_dict(self) -> dict:
        x1, y1, x2, y2 = self.box
        return {
            "kind": self.kind,
            "role": self.role,
            "label": self.label,
            "bbox": [x1, y1, x2, y2],
        }


def _text(draw: ImageDraw.ImageDraw, xy, text, fill, font):
    draw.text(xy, text, fill=fill, font=font)


def _paint_desktop(draw: ImageDraw.ImageDraw, theme: dict, title: str) -> None:
    draw.rectangle([0, 0, W, H], fill=theme["desk"])
    draw.rectangle([0, 0, W, 32], fill=theme["panel"])
    _text(draw, (12, 8), "Wharf Bell", fill=theme["panel_fg"], font=FONT_SM)
    _text(draw, (W - 150, 8), "14:22  Sat", fill=theme["panel_fg"], font=FONT_SM)
    # bottom taskbar hint, not a target
    draw.rectangle([0, H - 36, W, H], fill=theme["panel"])
    _text(draw, (16, H - 26), title, fill=theme["panel_fg"], font=FONT_SM)


def _paint_window_chrome(
    draw: ImageDraw.ImageDraw, theme: dict, origin: tuple[int, int], size: tuple[int, int], title: str
) -> tuple[int, int, int, int]:
    x, y = origin
    w, h = size
    draw.rectangle([x, y, x + w, y + h], fill=theme["win"], outline=theme["line"], width=1)
    draw.rectangle([x, y, x + w, y + 28], fill=theme["title"])
    _text(draw, (x + 10, y + 6), title, fill=theme["title_fg"], font=FONT_SM)
    # traffic lights (decorative)
    for i, col in enumerate(((196, 84, 72), (214, 168, 64), (88, 160, 96))):
        draw.ellipse([x + w - 68 + i * 18, y + 8, x + w - 54 + i * 18, y + 22], fill=col)
    return x + 8, y + 36, x + w - 8, y + h - 8


def _button(draw, theme, box, label, on: bool) -> None:
    x1, y1, x2, y2 = box
    # Full-box recolor so the post-click crop L1 is well above 2.0.
    fill = (255, 196, 32) if on else theme["btn"]
    fg = (20, 20, 20) if on else theme["btn_fg"]
    draw.rectangle([x1, y1, x2, y2], fill=fill, outline=theme["line"])
    _text(draw, (x1 + 8, y1 + (y2 - y1) // 2 - 8), label, fill=fg, font=FONT_SM)


def _checkbox(draw, theme, box, label, on: bool) -> None:
    x1, y1, x2, y2 = box
    draw.rectangle([x1, y1, x2, y2], fill=(255, 196, 32) if on else theme["win"])
    s = 16
    cy = y1 + (y2 - y1 - s) // 2
    draw.rectangle([x1 + 4, cy, x1 + 4 + s, cy + s], outline=theme["fg"], width=2)
    if on:
        draw.line([x1 + 7, cy + 8, x1 + 11, cy + 13, x1 + 18, cy + 4], fill=theme["btn_on"], width=3)
    _text(draw, (x1 + 28, y1 + 6), label, fill=theme["fg"], font=FONT_MD)


def _radio(draw, theme, box, label, on: bool) -> None:
    x1, y1, x2, y2 = box
    draw.rectangle([x1, y1, x2, y2], fill=(255, 196, 32) if on else theme["win"])
    cy = (y1 + y2) // 2
    draw.ellipse([x1 + 4, cy - 8, x1 + 20, cy + 8], outline=theme["fg"], width=2)
    if on:
        draw.ellipse([x1 + 8, cy - 4, x1 + 16, cy + 4], fill=theme["btn_on"])
    _text(draw, (x1 + 28, y1 + 6), label, fill=theme["fg"], font=FONT_MD)


def _tab(draw, theme, box, label, on: bool) -> None:
    x1, y1, x2, y2 = box
    fill = (255, 196, 32) if on else theme["cell"]
    fg = (20, 20, 20) if on else theme["fg"]
    draw.rectangle([x1, y1, x2, y2], fill=fill, outline=theme["line"])
    _text(draw, (x1 + 10, y1 + 6), label, fill=fg, font=FONT_SM)


def _cell(draw, theme, box, label, on: bool) -> None:
    x1, y1, x2, y2 = box
    fill = (255, 196, 32) if on else theme["cell"]
    fg = (20, 20, 20) if on else theme["fg"]
    draw.rectangle([x1, y1, x2, y2], fill=fill, outline=theme["line"])
    _text(draw, (x1 + 6, y1 + 6), label, fill=fg, font=FONT_SM)


def _modal_button(draw, theme, box, label, on: bool) -> None:
    _button(draw, theme, box, label, on)


PAINT = {
    "button": _button,
    "checkbox": _checkbox,
    "radio": _radio,
    "tab": _tab,
    "cell": _cell,
    "modal_button": _modal_button,
}


def build_scene(rng: random.Random) -> dict:
    theme_name = rng.choice(("dark", "light"))
    theme = THEMES[theme_name]
    title = rng.choice(TITLES)
    # window inside the desktop, below the top panel and above the taskbar
    ww = rng.randint(640, 980)
    wh = rng.randint(420, 620)
    ox = rng.randint(24, W - ww - 24)
    oy = rng.randint(48, H - 36 - wh - 8)
    content = (ox + 12, oy + 40, ox + ww - 12, oy + wh - 12)

    widgets: list[Widget] = []
    cx1, cy1, cx2, cy2 = content

    # toolbar row
    tools = rng.sample(TOOL_LABELS, k=3)
    bw = 120
    bh = 32
    gap = 10
    x = cx1
    y = cy1
    for lab in tools:
        box = _clip_box(x, y, x + bw, y + bh)
        widgets.append(Widget("button", lab, box, "toolbar-button"))
        x += bw + gap

    # checkboxes
    checks = rng.sample(CHECK_LABELS, k=3)
    y = cy1 + 48
    for i, lab in enumerate(checks):
        box = _clip_box(cx1, y + i * 32, cx1 + 220, y + i * 32 + 28)
        widgets.append(Widget("checkbox", lab, box, "checkbox"))

    # radios
    radios = list(RADIO_LABELS)
    rng.shuffle(radios)
    radios = radios[:3]
    y = cy1 + 48
    for i, lab in enumerate(radios):
        box = _clip_box(cx1 + 250, y + i * 32, cx1 + 470, y + i * 32 + 28)
        widgets.append(Widget("radio", lab, box, "radio"))

    # tabs
    tabs = list(TAB_LABELS)
    y = cy1 + 160
    x = cx1
    for lab in tabs:
        box = _clip_box(x, y, x + 90, y + 28)
        widgets.append(Widget("tab", lab, box, "tab"))
        x += 94

    # data table 3x3 cells (skip header row which is not clickable)
    headers = TABLE_HEADERS
    lots = rng.sample(TABLE_LOTS, k=3)
    table_x = cx1
    table_y = cy1 + 204
    col_w = 110
    row_h = 28
    for c, hlab in enumerate(headers):
        # header is chrome, not a target
        pass
    for r, lot in enumerate(lots):
        grams = 120 + rng.randint(0, 80)
        vals = (f"S-{rng.randint(10, 99)}", lot, str(grams), f"K{rng.randint(1, 9)}")
        for c, val in enumerate(vals):
            box = _clip_box(
                table_x + c * col_w,
                table_y + 26 + r * row_h,
                table_x + (c + 1) * col_w - 2,
                table_y + 26 + (r + 1) * row_h - 2,
            )
            widgets.append(Widget("cell", val, box, "table-cell"))

    # modal overlay sometimes, with its own buttons (higher z)
    modal = None
    if rng.random() < 0.45:
        mw, mh = 360, 160
        mx = ox + (ww - mw) // 2
        my = oy + (wh - mh) // 2
        ok = rng.choice(MODAL_OK)
        no = rng.choice(MODAL_NO)
        ok_box = _clip_box(mx + 24, my + mh - 52, mx + 160, my + mh - 16)
        no_box = _clip_box(mx + 180, my + mh - 52, mx + 330, my + mh - 16)
        widgets.append(Widget("modal_button", ok, ok_box, "modal-button"))
        widgets.append(Widget("modal_button", no, no_box, "modal-button"))
        modal = {"box": (mx, my, mx + mw, my + mh), "title": "Tack Slip", "ok": ok, "no": no}

    # A modal covers the parent. The clickable target is a dialog control so
    # the post-click pixels inside the box actually change.
    if modal is not None:
        target = rng.choice([w for w in widgets if w.kind == "modal_button"])
    else:
        target = rng.choice(widgets)
    prompt = _prompt(title, target)

    scene = {
        "theme": theme_name,
        "title": title,
        "origin": (ox, oy),
        "size": (ww, wh),
        "widgets": widgets,
        "target": target,
        "modal": modal,
        "prompt": prompt,
        "header_note": (table_x, table_y, headers),
    }
    return scene


def _prompt(title: str, target: Widget) -> str:
    lab = target.label
    if target.kind == "button":
        return f"In the {title} pane, press the toolbar control labeled {lab}."
    if target.kind == "checkbox":
        return f"In the {title} pane, tick the checkbox labeled {lab}."
    if target.kind == "radio":
        return f"In the {title} pane, choose the radio row labeled {lab}."
    if target.kind == "tab":
        return f"In the {title} pane, select the sheet tab labeled {lab}."
    if target.kind == "cell":
        return f"In the {title} pane, click the table cell whose text is {lab}."
    return f"In the {title} pane, press the dialog control labeled {lab}."


def render_scene(scene: dict, activated: bool) -> Image.Image:
    theme = THEMES[scene["theme"]]
    im = Image.new("RGB", (W, H), theme["desk"])
    draw = ImageDraw.Draw(im)
    _paint_desktop(draw, theme, scene["title"])
    ox, oy = scene["origin"]
    ww, wh = scene["size"]
    _paint_window_chrome(draw, theme, (ox, oy), (ww, wh), scene["title"])
    note = scene["header_note"]
    table_x, table_y, headers = note
    for c, hlab in enumerate(headers):
        draw.rectangle(
            [table_x + c * 110, table_y, table_x + (c + 1) * 110 - 2, table_y + 24],
            fill=theme["title"],
        )
        _text(draw, (table_x + c * 110 + 6, table_y + 4), hlab, fill=theme["title_fg"], font=FONT_SM)

    target_label = scene["target"].label if activated else None
    target_kind = scene["target"].kind
    # paint non-modal first, then modal chrome, then modal buttons
    for wdg in scene["widgets"]:
        if wdg.kind == "modal_button":
            continue
        on = activated and wdg.label == target_label and wdg.kind == target_kind and wdg is scene["target"]
        PAINT[wdg.kind](draw, theme, wdg.box, wdg.label, on)

    modal = scene["modal"]
    if modal:
        mx1, my1, mx2, my2 = modal["box"]
        draw.rectangle([mx1, my1, mx2, my2], fill=theme["modal"], outline=theme["line"], width=2)
        draw.rectangle([mx1, my1, mx2, my1 + 28], fill=theme["title"])
        _text(draw, (mx1 + 10, my1 + 6), modal["title"], fill=theme["title_fg"], font=FONT_SM)
        _text(draw, (mx1 + 16, my1 + 48), "Keep this slip on the tray?", fill=theme["fg"], font=FONT_MD)
        for wdg in scene["widgets"]:
            if wdg.kind != "modal_button":
                continue
            on = activated and wdg is scene["target"]
            PAINT[wdg.kind](draw, theme, wdg.box, wdg.label, on)
    return im


def mean_l1_inside(pre: Image.Image, post: Image.Image, box: tuple[int, int, int, int]) -> float:
    x1, y1, x2, y2 = box
    a = pre.crop((x1, y1, x2, y2)).convert("RGB")
    b = post.crop((x1, y1, x2, y2)).convert("RGB")
    pa, pb = a.tobytes(), b.tobytes()
    if not pa:
        return 0.0
    total = 0
    for u, v in zip(pa, pb):
        total += abs(u - v)
    # mean per-pixel L1 across RGB channels (sum of |dc| / pixels)
    pixels = (x2 - x1) * (y2 - y1)
    return total / pixels


def score_grounding_action(pred_xy, target_bbox, post_click_l1_changed, format_ok) -> float:
    """Verifiable GRPO reward in [-1, 1].

    Bands are disjoint so the ordering
    in-box+changed > in-box+noop > out-of-box > malformed
    holds for every geometry:
      malformed           -> -1.0
      out of box          -> [-0.50, 0.0)
      in box, no change   -> [0.25, 0.49]
      in box, state change-> [0.75, 1.0]
    Proximity is normalized distance from the click to the box center,
    scaled by half the box diagonal (floor 8 px).
    """
    if not format_ok:
        return -1.0
    try:
        x, y = float(pred_xy[0]), float(pred_xy[1])
        x0, y0, x1, y1 = (float(v) for v in target_bbox)
    except (TypeError, ValueError, IndexError):
        return -1.0
    if not (x1 > x0 and y1 > y0) or not all(math.isfinite(v) for v in (x, y, x0, y0, x1, y1)):
        return -1.0
    inside = (x0 <= x <= x1) and (y0 <= y <= y1)
    cx = (x0 + x1) / 2.0
    cy = (y0 + y1) / 2.0
    d = math.hypot(x - cx, y - cy)
    scale = max(8.0, 0.5 * math.hypot(x1 - x0, y1 - y0))
    prox = math.exp(-d / scale)  # 1 at center, in (0, 1]
    changed = bool(post_click_l1_changed)
    if inside and changed:
        return 0.75 + 0.25 * prox
    if inside and not changed:
        return 0.25 + 0.24 * prox
    # outside: nearer to the box scores higher, never reaches the in-box band
    return -0.50 + 0.49 * prox


def generate(out_dir: Path, count: int, seed: int) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    img_dir = out_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    jsonl = out_dir / "records.jsonl"
    with jsonl.open("w", encoding="utf-8") as fh:
        for i in range(count):
            scene = build_scene(rng)
            pre = render_scene(scene, activated=False)
            post = render_scene(scene, activated=True)
            pre_path = img_dir / f"{i:05d}_pre.png"
            post_path = img_dir / f"{i:05d}_post.png"
            pre.save(pre_path, format="PNG")
            post.save(post_path, format="PNG")
            target: Widget = scene["target"]
            x1, y1, x2, y2 = target.box
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2
            distractors = [w.as_dict() for w in scene["widgets"] if w is not target]
            rec = {
                "episode_id": f"synth-{seed}-{i:05d}",
                "split": "smoke",
                "family": "pillow-xfce",
                "seed": seed,
                "index": i,
                "theme": scene["theme"],
                "window_title": scene["title"],
                "width": W,
                "height": H,
                "pre_png": str(pre_path),
                "post_png": str(post_path),
                "pre_sha256": _sha256(pre_path),
                "post_sha256": _sha256(post_path),
                "target_bbox": [x1, y1, x2, y2],
                "center": [cx, cy],
                "prompt": scene["prompt"],
                "target": target.as_dict(),
                "distractor_boxes": distractors,
                "post_click_l1": round(mean_l1_inside(pre, post, target.box), 4),
            }
            fh.write(json.dumps(rec, ensure_ascii=True) + "\n")
    return jsonl


def main() -> None:
    p = argparse.ArgumentParser(description="Synthetic disjoint desktop grounding generator")
    p.add_argument("--out-dir", required=True, type=Path)
    p.add_argument("--count", required=True, type=int)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    if args.count < 1:
        raise SystemExit("--count must be >= 1")
    path = generate(args.out_dir, args.count, args.seed)
    print(f"wrote {args.count} records to {path}")


if __name__ == "__main__":
    main()
