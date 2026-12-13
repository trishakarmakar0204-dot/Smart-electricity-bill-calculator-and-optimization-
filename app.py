import hashlib
import hmac
import json
import math
import os
import re
from datetime import datetime, time
from io import BytesIO
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from matplotlib import colormaps
from matplotlib.figure import Figure
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (Image, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

SLOTS = 96  # a day split into 96 slots of 15 minutes
MAX_HISTORY = 50  # keep the latest 50 reports per account

APPLIANCES = {
    "LED Bulb": 10, "LED Tube Light": 30,
    "Ceiling Fan": 50, "AC": 1200,
    "Geyser": 2000, "Washing Machine": 550,
    "Table Fan": 30, "Computer": 100,
    "Laptop": 65, "Mobile Charger": 10,
    "Television": 80, "Refrigerator": 200,
    "Water Pump": 750, "Kitchen Chimney": 150,
    "Induction Cooktop": 2000, "Mixer Grinder": 500,
    "Electric Heater": 1500,
}

ICONS = {
    "LED Bulb": "💡", "LED Tube Light": "💡", "Ceiling Fan": "🌀",
    "AC": "❄️", "Geyser": "🚿", "Washing Machine": "🧺",
    "Table Fan": "🌬️", "Computer": "🖥️", "Laptop": "💻",
    "Mobile Charger": "🔋", "Television": "📺", "Refrigerator": "🧊",
    "Water Pump": "💧", "Kitchen Chimney": "🍳",
    "Induction Cooktop": "🔥", "Mixer Grinder": "🥤",
    "Electric Heater": "♨️",
}


def icon(name):
    return ICONS.get(name, "🔌")


KIND_OPTIONS = {
    "Can be moved (flexible)": "1",
    "Runs in a cycle (can be moved)": "2",
    "Must stay at this time (fixed)": "3",
}
KIND_SHORT = {"1": "Flexible", "2": "Cycle", "3": "Fixed"}

# (name, type, watts, hours per day, start slot)
EXAMPLE_HOME = [
    ("Refrigerator", "3", 200, 24, 0),
    ("AC", "1", 1200, 4, 13 * 4),
    ("Geyser", "1", 2000, 1, 13 * 4),
    ("Washing Machine", "2", 550, 1, 13 * 4),
    ("Ceiling Fan", "1", 50, 6, 12 * 4),
    ("LED Tube Light", "3", 30, 5, 18 * 4),
]

GRAPH_TYPES = [
    "Area - before vs after",
    "Bar - before vs after",
    "Step - before vs after",
    "Line - before vs after",
    "Stacked area - by appliance (after)",
    "Stacked area - by appliance (before)",
    "Pie - energy share",
    "Donut - energy share",
    "Bar - energy per appliance",
    "Timeline - usual vs new times",
    "Peak - before vs after",
]

USERS_FILE = Path(__file__).parent / "users.json"

# Domestic tariff slabs: (upper limit of the slab in units, rate in Rs per unit)
# Example: (34, 5.04) means units 1 to 34 cost Rs 5.04 each,
#          (60, 6.33) means units 35 to 60 cost Rs 6.33 each, and so on.
URBAN_SLABS = [
    (34, 5.04),
    (60, 6.33),
    (100, 7.12),
    (200, 7.52),
    (300, 7.69),
    (float("inf"), 9.22),
]
RURAL_SLABS = [
    (34, 5.00),
    (60, 6.24),
    (100, 6.89),
    (200, 7.44),
    (300, 7.61),
    (float("inf"), 9.22),
]
AREAS = ["Urban", "Rural"]
FIXED_CHARGE = 0.0  # Rs added to every bill (set it if you want a fixed charge)


# ============================================================
# PART 1: CALCULATION FUNCTIONS
# ============================================================
def time_text(slot):
    slot %= SLOTS
    return f"{slot // 4:02d}:{(slot % 4) * 15:02d}"


def calculate_energy(appliances, days):
    daily = sum(a[2] * a[3] / 1000 for a in appliances)
    return daily, daily * days


def calculate_bill(units, area="Urban"):
    """Energy charge for the units used, using the slabs of the chosen area."""
    slabs = URBAN_SLABS if area == "Urban" else RURAL_SLABS
    bill, lower = 0.0, 0
    for upper, rate in slabs:
        used = min(units, upper) - lower   # units that fall inside this slab
        if used > 0:
            bill += used * rate
        lower = upper
        if units <= upper:
            break
    return bill + FIXED_CHARGE


def limit_text(res):
    """The sanctioned load of a report, in kVA and in watts."""
    kva = res.get("sanctioned_kva", res["sanctioned"] / 1000)
    return f"{kva:.2f} kVA ({res['sanctioned']:.0f} W)"


def tariff_text(res):
    area = res.get("area")
    return f"Domestic {area}" if area else "Older report (illustrative rates)"


def duration_slots(appliance):
    return math.ceil(appliance[3] * 4)


def change_load(load, appliance, start, direction=1):
    for j in range(duration_slots(appliance)):
        load[(start + j) % SLOTS] += direction * appliance[2]


def calculate_score(load, sanctioned):
    peak = max(load)
    return (max(0, peak - sanctioned),
            peak, sum(x * x for x in load))


def optimize_schedule(appliances, shift_slots, sanctioned, passes=3):
    load = [0.0] * SLOTS
    schedule = {}

    for i, a in enumerate(appliances):
        if a[1] == "3":
            schedule[i] = a[4]
            change_load(load, a, a[4])

    flexible = [(i, a) for i, a in enumerate(appliances)
                if a[1] in ("1", "2")]
    flexible.sort(key=lambda x: x[1][2] * x[1][3], reverse=True)

    candidates = {
        i: sorted({(a[4] + offset) % SLOTS
                   for offset in range(-shift_slots, shift_slots + 1)})
        for i, a in flexible
    }

    for i, a in flexible:
        best_start, best_score = a[4], None
        for start in candidates[i]:
            trial = load.copy()
            change_load(trial, a, start)
            score = calculate_score(trial, sanctioned)
            if best_score is None or score < best_score:
                best_start, best_score = start, score
        schedule[i] = best_start
        change_load(load, a, best_start)

    for _ in range(passes):
        changed = False
        for i, a in flexible:
            old_start = schedule[i]
            change_load(load, a, old_start, -1)
            best_start, best_score = old_start, None
            for start in candidates[i]:
                trial = load.copy()
                change_load(trial, a, start)
                score = calculate_score(trial, sanctioned)
                if best_score is None or score < best_score:
                    best_start, best_score = start, score
            schedule[i] = best_start
            change_load(load, a, best_start)
            if old_start != best_start:
                changed = True
        if not changed:
            break

    return load, schedule


def make_timetable(appliances, schedule):
    rows = []
    for i, a in enumerate(appliances):
        new_start = schedule[i]
        rows.append({
            "Appliance": a[0],
            "Power (W)": a[2],
            "Hours": f"{a[3]:.2f}",
            "Usual start": time_text(a[4]),
            "New start": time_text(new_start),
            "New end": time_text(new_start + duration_slots(a)),
            "What to do": "Keep as is" if new_start == a[4]
                          else "Move to new time",
        })
    rows.sort(key=lambda r: r["New start"])
    return rows


# ============================================================
# PART 2: LOGIN SYSTEM AND REPORT HISTORY (saved in users.json)
# ============================================================
def load_users():
    if USERS_FILE.exists():
        try:
            return json.loads(USERS_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_users(users):
    USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")


def hash_password(password, salt_hex):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"),
        bytes.fromhex(salt_hex), 200_000).hex()


def create_user(username, password):
    users = load_users()
    if username in users:
        return False
    salt = os.urandom(16).hex()
    users[username] = {"salt": salt,
                       "hash": hash_password(password, salt),
                       "appliances": [], "history": []}
    save_users(users)
    return True


def check_login(username, password):
    user = load_users().get(username)
    if not user:
        return False
    return hmac.compare_digest(user["hash"],
                               hash_password(password, user["salt"]))


def load_user_appliances(username):
    saved = load_users().get(username, {}).get("appliances", [])
    return [tuple(a) for a in saved]


def save_user_appliances():
    username = st.session_state.get("user")
    if not username:
        return
    users = load_users()
    if username in users:
        users[username]["appliances"] = [
            list(a) for a in st.session_state.appliances]
        save_users(users)


def created_key(report):
    try:
        return datetime.strptime(report["created"], "%d %b %Y, %H:%M")
    except (ValueError, KeyError):
        return datetime.min


def load_history(username):
    return load_users().get(username, {}).get("history", [])


def add_history(username, res):
    users = load_users()
    if username not in users:
        return
    entry = {k: v for k, v in res.items() if k != "sig"}
    history = users[username].setdefault("history", [])
    history.insert(0, entry)          # newest report first
    del history[MAX_HISTORY:]
    save_users(users)


def delete_history_item(username, report_id):
    users = load_users()
    if username in users:
        users[username]["history"] = [
            h for h in users[username].get("history", [])
            if h["id"] != report_id]
        save_users(users)


def clear_history(username):
    users = load_users()
    if username in users:
        users[username]["history"] = []
        save_users(users)


REPORT_KEYS = ["id", "created", "days", "original_load", "optimized_load",
               "original_peak", "optimized_peak", "daily", "monthly",
               "bill", "timetable", "shift_hours", "sanctioned"]
ROW_KEYS = ["Appliance", "Power (W)", "Hours", "Usual start",
            "New start", "New end", "What to do"]


def is_number(x):
    return (isinstance(x, (int, float)) and not isinstance(x, bool)
            and math.isfinite(x))


def clean_report(h):
    """Returns a safe copy of a report, or None if it looks wrong."""
    try:
        if not isinstance(h, dict) or any(k not in h for k in REPORT_KEYS):
            return None
        if not (isinstance(h["id"], str)
                and re.fullmatch(r"[0-9a-f]{8}", h["id"])):
            return None
        if not (isinstance(h["created"], str) and len(h["created"]) <= 40):
            return None
        if not (isinstance(h["days"], int) and 1 <= h["days"] <= 366):
            return None
        for k in ("original_peak", "optimized_peak", "daily", "monthly",
                  "bill", "shift_hours", "sanctioned"):
            if not is_number(h[k]):
                return None
        for k in ("original_load", "optimized_load"):
            if not (isinstance(h[k], list) and len(h[k]) == SLOTS
                    and all(is_number(v) for v in h[k])):
                return None
        rows = h["timetable"]
        if not isinstance(rows, list) or not rows or len(rows) > 100:
            return None
        clean_rows = []
        for r in rows:
            if not isinstance(r, dict) or any(k not in r for k in ROW_KEYS):
                return None
            for k in ("Appliance", "Hours", "Usual start", "New start",
                      "New end", "What to do"):
                if not isinstance(r[k], str) or len(r[k]) > 40:
                    return None
            for k in ("Usual start", "New start", "New end"):
                if not re.fullmatch(r"\d{2}:\d{2}", r[k]):
                    return None
            hours = float(r["Hours"])
            if not (is_number(r["Power (W)"]) and math.isfinite(hours)
                    and 0 <= hours <= 24):
                return None
            clean_rows.append({k: r[k] for k in ROW_KEYS})
        entry = {k: h[k] for k in REPORT_KEYS}
        entry["timetable"] = clean_rows
        for k in ("sanctioned_kva", "power_factor"):
            if k in h:
                if not is_number(h[k]):
                    return None
                entry[k] = h[k]
        if "area" in h:
            if h["area"] not in AREAS:
                return None
            entry["area"] = h["area"]
        return entry
    except (TypeError, ValueError):
        return None


def restore_history(username, raw_bytes):
    """Adds reports from a backup file. Returns (added, skipped) or None."""
    try:
        data = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, list):
        return None
    users = load_users()
    if username not in users:
        return None
    history = users[username].setdefault("history", [])
    known = {h["id"] for h in history}
    added = skipped = 0
    for item in data:
        entry = clean_report(item)
        if entry is None or entry["id"] in known:
            skipped += 1
            continue
        history.append(entry)
        known.add(entry["id"])
        added += 1
    history.sort(key=created_key, reverse=True)
    del history[MAX_HISTORY:]
    save_users(users)
    return added, skipped


# ============================================================
# PART 3: PDF REPORT
# ============================================================
def small_table(data, col_widths, header_color):
    t = Table(data, colWidths=col_widths)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_color)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def build_pdf(username, res, full_report=True,
              graph_kind="Area - before vs after"):
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
        topMargin=1.5 * cm, bottomMargin=1.5 * cm,
        title="Home Load Optimizer Report")
    styles = getSampleStyleSheet()
    normal = styles["BodyText"]
    h2 = ParagraphStyle("h2", parent=styles["Heading2"],
                        textColor=colors.HexColor("#5B21B6"),
                        spaceBefore=12, spaceAfter=6, keepWithNext=1)
    small = ParagraphStyle("small", parent=normal, fontSize=8,
                           textColor=colors.HexColor("#6B7280"))

    story = []
    title = ("Home Load Optimizer - Report" if full_report
             else "Home Load Optimizer - New Timetable")
    banner_t = Table(
        [[Paragraph(f'<font color="white" size="17"><b>{title}</b></font>',
                    normal)]], colWidths=[doc.width])
    banner_t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#7C3AED")),
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
    ]))
    story += [banner_t, Spacer(1, 10)]

    info = [
        ["Prepared for", username, "Billing period",
         f"{res['days']} days"],
        ["Max shifting", f"+/- {res['shift_hours']:.2f} hours",
         "Sanctioned load", limit_text(res)],
        ["Tariff", tariff_text(res), "Power factor",
         f"{res.get('power_factor', 1.0):.2f}"],
        ["Generated on", res.get("created",
                                 datetime.now().strftime("%d %b %Y, %H:%M")),
         "Total energy for", f"{res['days']} days"],
    ]
    info_t = Table(info, colWidths=[3 * cm, 5.7 * cm, 3.3 * cm, 5.4 * cm])
    info_t.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#5B21B6")),
        ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#5B21B6")),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F5F3FF")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story += [info_t]

    if full_report:
        reduction = res["original_peak"] - res["optimized_peak"]
        story.append(Paragraph("Summary", h2))
        if reduction > 0:
            story.append(Paragraph(
                f"Rescheduling lowers the highest power use from "
                f"<b>{res['original_peak']:.0f} W</b> to "
                f"<b>{res['optimized_peak']:.0f} W</b> "
                f"(a reduction of {reduction:.0f} W).", normal))
        else:
            story.append(Paragraph(
                "The appliances are already well spread out, so no "
                "reduction in peak load was possible within the shifting "
                "limit.", normal))
        status = ("Within" if res["optimized_peak"] <= res["sanctioned"]
                  else "Above")
        story.append(Paragraph(
            f"Status: <b>{status}</b> the sanctioned load of "
            f"{limit_text(res)}.", normal))

        story.append(Paragraph("Peak load", h2))
        story.append(small_table(
            [["Before", "After", "Reduction"],
             [f"{res['original_peak']:.0f} W",
              f"{res['optimized_peak']:.0f} W", f"{reduction:.0f} W"]],
            [5.8 * cm] * 3, "#2563EB"))

        story.append(Paragraph("Energy and bill", h2))
        story.append(small_table(
            [["Daily energy", f"Energy for {res['days']} days",
              "Estimated bill"],
             [f"{res['daily']:.2f} kWh", f"{res['monthly']:.2f} kWh",
              f"Rs. {res['bill']:.2f}"]],
            [5.8 * cm] * 3, "#0D9488"))

        story.append(Paragraph(f"Graph: {graph_kind}", h2))
        png = graph_png(res, graph_kind, report_items(res))
        img_w, img_h = ImageReader(BytesIO(png)).getSize()
        width = doc.width
        height = width * img_h / img_w
        max_height = 10 * cm          # keep tall graphs on the page
        if height > max_height:
            width, height = width * max_height / height, max_height
        story.append(Image(BytesIO(png), width=width, height=height))

    story.append(Paragraph("New appliance timetable", h2))
    heads = ["Appliance", "Power (W)", "Hours", "Usual start",
             "New start", "New end", "What to do"]
    data = [heads] + [[r[h] for h in heads] for r in res["timetable"]]
    t = Table(data, repeatRows=1,
              colWidths=[4.2 * cm, 1.9 * cm, 1.6 * cm, 2.2 * cm,
                         2.2 * cm, 2.2 * cm, 3.1 * cm])
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7C3AED")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for n, row in enumerate(res["timetable"], start=1):
        if row["What to do"] == "Move to new time":
            style.append(("BACKGROUND", (0, n), (-1, n),
                          colors.HexColor("#FEF3C7")))
        else:
            style.append(("BACKGROUND", (0, n), (-1, n),
                          colors.HexColor("#ECFDF5")))
    t.setStyle(TableStyle(style))
    story.append(t)

    story.append(Spacer(1, 10))
    story.append(Paragraph(
        "Yellow rows should be moved to the new time. Green rows stay as "
        "they are. The bill is an estimate of the energy charge only, "
        "using the slabs of the chosen tariff.", small))

    doc.build(story)
    return buf.getvalue()


# ============================================================
# PART 4: GRAPHS (all drawn from a report's timetable)
# ============================================================
BEFORE_AFTER_COLORS = ["#EF4444", "#10B981"]


def slot_of(text):
    h, m = text.split(":")
    return int(h) * 4 + int(m) // 15


def report_items(res):
    items = []
    for r in res["timetable"]:
        hours = float(r["Hours"])
        items.append({
            "name": r["Appliance"], "power": r["Power (W)"],
            "hours": hours, "slots": math.ceil(hours * 4),
            "usual": slot_of(r["Usual start"]),
            "new": slot_of(r["New start"]),
        })
    return items


def usage_by_slot(items, which):
    data = {}
    for it in items:
        column = data.setdefault(it["name"], [0.0] * SLOTS)
        for j in range(it["slots"]):
            column[(it[which] + j) % SLOTS] += it["power"]
    return pd.DataFrame(data, index=[time_text(s) for s in range(SLOTS)])


def energy_share(items):
    totals = {}
    for it in items:
        totals[it["name"]] = (totals.get(it["name"], 0)
                              + it["power"] * it["hours"] / 1000)
    df = pd.DataFrame({"Appliance": list(totals),
                       "Energy (kWh/day)": [round(v, 3)
                                            for v in totals.values()]})
    total = df["Energy (kWh/day)"].sum() or 1
    df["Share (%)"] = (df["Energy (kWh/day)"] / total * 100).round(1)
    return df.sort_values("Energy (kWh/day)", ascending=False)


def timeline_data(items):
    rows, order = [], []
    for n, it in enumerate(items, start=1):
        for version, key in (("Usual", "usual"), ("New", "new")):
            label = f"{n}. {it['name']} ({version.lower()})"
            order.append(label)
            start = it[key] % SLOTS
            end = start + it["slots"]
            parts = [(start, end)] if end <= SLOTS else [
                (start, SLOTS), (0, end - SLOTS)]
            for a, b in parts:
                rows.append({"Label": label, "Version": version,
                             "Start": a / 4, "End": b / 4,
                             "Time": f"{time_text(start)} to "
                                     f"{time_text(start + it['slots'])}"})
    return pd.DataFrame(rows), order


def draw_graph(res, kind, items):
    chart_data = pd.DataFrame(
        {"Before": res["original_load"], "After": res["optimized_load"]},
        index=[time_text(s) for s in range(SLOTS)])
    palette = alt.Scale(scheme="category20")

    if kind.startswith("Area"):
        st.area_chart(chart_data, color=BEFORE_AFTER_COLORS, stack=False)

    elif kind.startswith("Bar - before"):
        st.bar_chart(chart_data, color=BEFORE_AFTER_COLORS, stack=False)

    elif kind.startswith("Line"):
        st.line_chart(chart_data, color=BEFORE_AFTER_COLORS)

    elif kind.startswith("Step"):
        long_data = chart_data.reset_index(names="Time").melt(
            "Time", var_name="When", value_name="Power (W)")
        step = alt.Chart(long_data).mark_line(
            interpolate="step-after", strokeWidth=3).encode(
            x=alt.X("Time:N", sort=None,
                    axis=alt.Axis(labelOverlap=True,
                                  values=chart_data.index[::8].tolist())),
            y="Power (W):Q",
            color=alt.Color("When:N", scale=alt.Scale(
                domain=["Before", "After"], range=BEFORE_AFTER_COLORS)))
        st.altair_chart(step, width="stretch")

    elif kind.startswith("Stacked area"):
        which = "new" if "(after)" in kind else "usual"
        st.area_chart(usage_by_slot(items, which))
        st.caption("Each colour is one appliance. The top edge is the "
                   "total power of your home.")

    elif kind.startswith(("Pie", "Donut")):
        share = energy_share(items)
        inner = 75 if kind.startswith("Donut") else 0
        pie = alt.Chart(share).mark_arc(
            innerRadius=inner, outerRadius=140, stroke="white").encode(
            theta=alt.Theta("Energy (kWh/day):Q", stack=True),
            color=alt.Color("Appliance:N", scale=palette,
                            legend=alt.Legend(title=None)),
            tooltip=["Appliance", "Energy (kWh/day)", "Share (%)"])
        left, right = st.columns([3, 2])
        left.altair_chart(pie, width="stretch")
        right.dataframe(share, hide_index=True, width="stretch")

    elif kind.startswith("Bar - energy"):
        share = energy_share(items)
        bars = alt.Chart(share).mark_bar(cornerRadiusEnd=6).encode(
            x=alt.X("Energy (kWh/day):Q"),
            y=alt.Y("Appliance:N", sort="-x", title=None),
            color=alt.Color("Appliance:N", scale=palette, legend=None),
            tooltip=["Appliance", "Energy (kWh/day)", "Share (%)"])
        st.altair_chart(bars, width="stretch")

    elif kind.startswith("Timeline"):
        tl, order = timeline_data(items)
        chart = alt.Chart(tl).mark_bar(cornerRadius=4, height=14).encode(
            x=alt.X("Start:Q", scale=alt.Scale(domain=[0, 24]),
                    axis=alt.Axis(values=list(range(0, 25, 3)),
                                  title="Hour of the day")),
            x2="End:Q",
            y=alt.Y("Label:N", sort=order, title=None),
            color=alt.Color("Version:N", scale=alt.Scale(
                domain=["Usual", "New"], range=BEFORE_AFTER_COLORS)),
            tooltip=["Label", "Time"]).properties(
            height=max(120, 22 * len(order)))
        st.altair_chart(chart, width="stretch")
        st.caption("Red bars show your usual time, green bars show the "
                   "new time.")

    elif kind.startswith("Peak"):
        peaks = pd.DataFrame({
            "Stage": ["Before", "After"],
            "Peak (W)": [res["original_peak"], res["optimized_peak"]]})
        bars = alt.Chart(peaks).mark_bar(
            cornerRadiusTopLeft=10, cornerRadiusTopRight=10, size=80).encode(
            x=alt.X("Stage:N", sort=["Before", "After"], title=None),
            y=alt.Y("Peak (W):Q"),
            color=alt.Color("Stage:N", legend=None, scale=alt.Scale(
                domain=["Before", "After"], range=BEFORE_AFTER_COLORS)),
            tooltip=["Stage", "Peak (W)"])
        line = alt.Chart(pd.DataFrame({"y": [res["sanctioned"]]})).mark_rule(
            strokeDash=[6, 4], color="#2563EB", strokeWidth=2).encode(
            y="y:Q")
        st.altair_chart(bars + line, width="stretch")
        st.caption(f"The blue dashed line is your sanctioned load "
                   f"({limit_text(res)}).")


def graph_png(res, kind, items):
    """Draws the chosen graph as a PNG picture for the PDF."""
    red, green = BEFORE_AFTER_COLORS
    x = list(range(SLOTS))
    before, after = res["original_load"], res["optimized_load"]
    fig = Figure(figsize=(8, 3.8), dpi=170)
    ax = fig.subplots()
    time_axis = True

    def tidy_time_axis():
        ax.set_xlim(0, SLOTS - 1)
        ax.set_xticks(range(0, SLOTS, 8))
        ax.set_xticklabels([time_text(s) for s in range(0, SLOTS, 8)],
                           fontsize=7)
        ax.set_ylabel("Power (W)", fontsize=8)
        ax.grid(alpha=0.25)
        ax.tick_params(axis="y", labelsize=7)

    if kind.startswith("Area"):
        ax.fill_between(x, before, color=red, alpha=0.35)
        ax.fill_between(x, after, color=green, alpha=0.35)
        ax.plot(x, before, color=red, linewidth=1.6, label="Before")
        ax.plot(x, after, color=green, linewidth=1.6, label="After")

    elif kind.startswith("Bar - before"):
        w = 0.42
        ax.bar([i - w / 2 for i in x], before, width=w, color=red,
               label="Before")
        ax.bar([i + w / 2 for i in x], after, width=w, color=green,
               label="After")

    elif kind.startswith("Line"):
        ax.plot(x, before, color=red, linewidth=1.8, label="Before")
        ax.plot(x, after, color=green, linewidth=1.8, label="After")

    elif kind.startswith("Step"):
        ax.step(x, before, where="post", color=red, linewidth=2,
                label="Before")
        ax.step(x, after, where="post", color=green, linewidth=2,
                label="After")

    elif kind.startswith("Stacked area"):
        which = "new" if "(after)" in kind else "usual"
        df = usage_by_slot(items, which)
        cmap = colormaps["tab20"]
        bottom = [0.0] * SLOTS
        for n, column in enumerate(df.columns):
            values = df[column].tolist()
            top = [b + v for b, v in zip(bottom, values)]
            ax.fill_between(x, bottom, top, step="post",
                            color=cmap(n % 20), label=column)
            bottom = top

    elif kind.startswith(("Pie", "Donut")):
        time_axis = False
        share = energy_share(items)
        cmap = colormaps["tab20"]
        wedges, _ = ax.pie(
            share["Energy (kWh/day)"].tolist(), startangle=90,
            counterclock=False,
            colors=[cmap(i % 20) for i in range(len(share))],
            wedgeprops=dict(width=0.45 if kind.startswith("Donut") else 1,
                            edgecolor="white"))
        names = [f"{n} ({p}%)" for n, p in
                 zip(share["Appliance"], share["Share (%)"])]
        ax.legend(wedges, names, loc="center left",
                  bbox_to_anchor=(1.0, 0.5), fontsize=8, frameon=False)
        ax.set_aspect("equal")

    elif kind.startswith("Bar - energy"):
        time_axis = False
        share = energy_share(items).iloc[::-1]
        cmap = colormaps["tab20"]
        ax.barh(share["Appliance"], share["Energy (kWh/day)"],
                color=[cmap(i % 20) for i in range(len(share))])
        ax.set_xlabel("Energy (kWh per day)", fontsize=8)
        ax.tick_params(labelsize=8)
        ax.grid(axis="x", alpha=0.25)

    elif kind.startswith("Timeline"):
        time_axis = False
        tl, order = timeline_data(items)
        fig.set_size_inches(8, max(3.2, 0.3 * len(order) + 1.2))
        for _, row in tl.iterrows():
            y = order.index(row["Label"])
            ax.broken_barh([(row["Start"], row["End"] - row["Start"])],
                           (y - 0.35, 0.7),
                           facecolors=red if row["Version"] == "Usual"
                           else green)
        ax.set_yticks(range(len(order)))
        ax.set_yticklabels(order, fontsize=7)
        ax.invert_yaxis()
        ax.set_xlim(0, 24)
        ax.set_xticks(range(0, 25, 3))
        ax.set_xlabel("Hour of the day (red = usual, green = new)",
                      fontsize=8)
        ax.tick_params(axis="x", labelsize=8)
        ax.grid(axis="x", alpha=0.25)

    else:  # Peak - before vs after
        time_axis = False
        bars = ax.bar(["Before", "After"],
                      [res["original_peak"], res["optimized_peak"]],
                      color=[red, green], width=0.45)
        for bar in bars:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                    f"{bar.get_height():.0f} W", ha="center", va="bottom",
                    fontsize=9)
        ax.axhline(res["sanctioned"], color="#2563EB", linestyle="--",
                   linewidth=1.6,
                   label=f"Sanctioned load ({limit_text(res)})")
        ax.set_ylabel("Peak power (W)", fontsize=8)
        ax.set_ylim(0, max(res["original_peak"], res["optimized_peak"],
                           res["sanctioned"]) * 1.2)
        ax.grid(axis="y", alpha=0.25)

    if time_axis:
        tidy_time_axis()
    handles, labels = ax.get_legend_handles_labels()
    if labels and not kind.startswith(("Pie", "Donut")):
        ax.legend(fontsize=7, loc="upper right" if kind.startswith("Peak")
                  else "upper left", ncol=3 if len(labels) > 3 else 1,
                  frameon=False)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    buf = BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    return buf.getvalue()


# ============================================================
# PART 5: LOOK AND FEEL
# ============================================================
st.set_page_config(page_title="Home Load Optimizer", page_icon="⚡",
                   layout="wide")

st.markdown("""
<style>
.banner {background: linear-gradient(110deg,#6D28D9,#2563EB 55%,#06B6D4);
         padding: 1.5rem 1.8rem; border-radius: 20px; margin-bottom: .9rem;
         box-shadow: 0 8px 22px rgba(79,70,229,.30);}
.banner-title {font-size: 2.1rem; font-weight: 800; color: white; margin: 0;}
.banner-sub {color: white; opacity: .93; margin: .3rem 0 0 0;
             font-size: 1.02rem;}
.steps {display: flex; gap: .5rem; flex-wrap: wrap; margin: 0 0 1.1rem 0;}
.step {background: #EDE9FE; color: #5B21B6; padding: .32rem .85rem;
       border-radius: 999px; font-weight: 700; font-size: .85rem;}
.card {border-radius: 16px; padding: 1rem 1.2rem; color: white;
       box-shadow: 0 4px 14px rgba(0,0,0,.15); margin-bottom: .8rem;
       transition: transform .15s ease, box-shadow .15s ease;}
.card:hover {transform: translateY(-3px);
             box-shadow: 0 8px 20px rgba(0,0,0,.22);}
.card-label {font-size: .9rem; opacity: .93;}
.card-value {font-size: 1.85rem; font-weight: 800; line-height: 1.2;}
.card-note {font-size: .8rem; opacity: .9;}
.feature-box {background: linear-gradient(160deg,#4C1D95,#2563EB);
              color: white; border-radius: 20px; padding: 1.4rem 1.5rem;
              box-shadow: 0 8px 22px rgba(76,29,149,.30);}
.feature-box h3 {color: white; margin-top: 0;}
.feature {background: rgba(255,255,255,.14); border-radius: 12px;
          padding: .65rem .9rem; margin-bottom: .6rem; color: white;}
.footer {text-align: center; color: #6B7280; font-size: .8rem;
         margin-top: 2.2rem;}
.stButton > button, .stDownloadButton > button {
    border-radius: 12px; font-weight: 600;
    transition: transform .12s ease, box-shadow .12s ease;}
.stButton > button:hover, .stDownloadButton > button:hover {
    transform: translateY(-1px); box-shadow: 0 4px 12px rgba(0,0,0,.18);}
button[data-baseweb="tab"] {font-size: 1.05rem; font-weight: 700;}

/* The button that opens Settings: a bright box with 3 lines */
button[data-testid="stExpandSidebarButton"],
[data-testid="stSidebarCollapsedControl"] button {
    background: linear-gradient(135deg,#7C3AED,#2563EB) !important;
    border: none !important; border-radius: 14px !important;
    width: 3rem !important; height: 3rem !important;
    display: flex !important; align-items: center; justify-content: center;
    box-shadow: 0 4px 14px rgba(79,70,229,.45);}
button[data-testid="stExpandSidebarButton"] > *,
[data-testid="stSidebarCollapsedControl"] button > * {display: none !important;}
button[data-testid="stExpandSidebarButton"]::before,
[data-testid="stSidebarCollapsedControl"] button::before {
    content: ""; display: block; width: 22px; height: 3px;
    border-radius: 2px; background: #fff;
    box-shadow: 0 -7px 0 #fff, 0 7px 0 #fff;}
/* The button that closes Settings */
[data-testid="stSidebarCollapseButton"] button {
    background: linear-gradient(135deg,#7C3AED,#2563EB) !important;
    border: none !important; border-radius: 12px !important;
    width: 2.6rem !important; height: 2.6rem !important;
    display: flex !important; align-items: center; justify-content: center;}
[data-testid="stSidebarCollapseButton"] button > * {display: none !important;}
[data-testid="stSidebarCollapseButton"] button::before {
    content: "×"; color: #fff; font-size: 2rem; line-height: 1;}
.mobile-hint {display: none; background: #EDE9FE; color: #5B21B6;
              border-radius: 12px; padding: .55rem .8rem;
              margin: 0 0 .8rem 0; font-weight: 600; font-size: .9rem;}
@media (max-width: 768px) {.mobile-hint {display: block;}}
</style>
""", unsafe_allow_html=True)


def banner(subtitle):
    st.markdown(
        f'<div class="banner"><div class="banner-title">'
        f'⚡ Home Load Optimizer</div>'
        f'<div class="banner-sub">{subtitle}</div></div>',
        unsafe_allow_html=True)


def steps_strip():
    st.markdown(
        '<div class="steps"><span class="step">① Add appliances</span>'
        '<span class="step">② Click Optimize at the end</span>'
        '<span class="step">③ Scroll down for results and PDF</span>'
        '<span class="step">④ Find it later in History</span></div>',
        unsafe_allow_html=True)


def card(label, value, color1, color2, note=""):
    st.markdown(
        f'<div class="card" style="background: linear-gradient(135deg,'
        f'{color1},{color2});"><div class="card-label">{label}</div>'
        f'<div class="card-value">{value}</div>'
        f'<div class="card-note">{note}</div></div>',
        unsafe_allow_html=True)


def footer():
    st.markdown('<div class="footer">⚡ Home Load Optimizer · Bill '
                'estimates use illustrative slab rates</div>',
                unsafe_allow_html=True)


THEME_COLORS = {
    "dark": {"BG": "#0B1020", "SIDE": "#121A33", "TEXT": "#E5E7EB",
             "MUTED": "#9CA3AF", "INP": "#1B2440", "BORDER": "#334155",
             "ALERT": "rgba(255,255,255,.08)", "EXP": "#121A33"},
    "light": {"BG": "#FFFFFF", "SIDE": "#F5F3FF", "TEXT": "#1F2937",
              "MUTED": "#6B7280", "INP": "#FFFFFF", "BORDER": "#D1D5DB",
              "ALERT": "rgba(124,58,237,.08)", "EXP": "#FAF5FF"},
}

THEME_CSS = """
.stApp {background: __BG__ !important;}
[data-testid="stHeader"] {background: transparent !important;}
[data-testid="stSidebar"], [data-testid="stSidebar"] > div {
    background: __SIDE__ !important;}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp p,
.stApp li, .stApp label, [data-testid="stMarkdownContainer"],
[data-testid="stWidgetLabel"], [data-testid="stWidgetLabel"] p,
[data-testid="stRadio"] label, [data-testid="stRadio"] p,
[data-testid="stToggle"] p, [data-testid="stCheckbox"] p {
    color: __TEXT__ !important;}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
    color: __MUTED__ !important;}
[data-baseweb="input"], [data-baseweb="base-input"],
[data-baseweb="select"] > div, [data-baseweb="textarea"] {
    background: __INP__ !important; border-color: __BORDER__ !important;}
[data-baseweb="input"] input, [data-baseweb="select"] div,
[data-baseweb="select"] span, [data-baseweb="select"] input {
    color: __TEXT__ !important; -webkit-text-fill-color: __TEXT__ !important;}
[data-testid="stNumberInputContainer"], [data-testid="stTextInputRootElement"],
[data-testid="stSelectbox"] div:has(> input), [data-testid="stTextArea"] textarea {
    background: __INP__ !important; border-color: __BORDER__ !important;}
.stApp input, .stApp textarea {
    color: __TEXT__ !important; -webkit-text-fill-color: __TEXT__ !important;
    caret-color: __TEXT__ !important;}
[data-testid="stSelectbox"] div, [data-testid="stSelectbox"] span {
    color: __TEXT__ !important;}
[data-testid="stNumberInputContainer"] button {
    background: __INP__ !important; color: __TEXT__ !important;}
[data-baseweb="popover"] > div, [data-baseweb="menu"],
ul[role="listbox"] {background: __INP__ !important;}
[data-baseweb="popover"] li, [data-baseweb="menu"] li, [role="option"] {
    color: __TEXT__ !important; background: __INP__ !important;}
button[data-testid="stBaseButton-secondary"] {
    background: __INP__ !important; border-color: __BORDER__ !important;}
button[data-testid="stBaseButton-secondary"] p {color: __TEXT__ !important;}
[data-testid="stExpander"] {
    background: __EXP__ !important; border-color: __BORDER__ !important;}
[data-testid="stExpander"] summary,
[data-testid="stExpander"] summary p {color: __TEXT__ !important;}
[data-testid="stAlert"], [data-testid="stAlertContainer"] {
    background: __ALERT__ !important;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {
    background: rgba(16,185,129,.20) !important;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]) {
    background: rgba(59,130,246,.20) !important;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {
    background: rgba(245,158,11,.22) !important;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {
    background: rgba(239,68,68,.20) !important;}
[data-testid="stAlertContainer"] p, [data-testid="stAlertContainer"] a,
[data-testid="stAlertContainer"] li {color: __TEXT__ !important;}
[data-testid="stTimeInputTimeDisplay"],
[data-testid="stTimeInputTimeDisplay"] > div {
    background: __INP__ !important; border-color: __BORDER__ !important;}
[data-testid="stTimeInputTimeDisplay"] span {color: __TEXT__ !important;}
[data-testid="stToolbar"] button, [data-testid="stToolbar"] button span,
[data-testid="stToolbar"] button svg {
    color: __TEXT__ !important; fill: __TEXT__ !important;}
[data-testid="stTooltipIcon"] svg {
    color: __MUTED__ !important; fill: __MUTED__ !important;}
[data-testid="stFileUploaderDropzone"] {background: __INP__ !important;}
[data-testid="stFileUploaderDropzone"] * {color: __TEXT__ !important;}
button[data-baseweb="tab"] {color: __TEXT__ !important;}
hr {border-color: __BORDER__ !important;}
[data-testid="stDataFrame"], [data-testid="stVegaLiteChart"],
[data-testid="stArrowVegaLiteChart"] {filter: invert(1) hue-rotate(180deg);}
.stApp .banner *, .stApp .card *, .stApp .feature-box *,
.stApp .feature {color: #fff !important;}
.stApp .step {color: #5B21B6 !important;}
.stApp .mobile-hint {color: #5B21B6 !important;}
.stApp .footer {color: __MUTED__ !important;}
"""


def current_base_theme():
    """The theme Streamlit itself is showing right now: light or dark."""
    try:
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:
        return "light"


def theme_switch():
    """Dark / bright switch. Changes the look of the page for this visit."""
    base_dark = current_base_theme() == "dark"
    if "dark_mode" not in st.session_state:
        st.session_state.dark_mode = base_dark
    dark = st.toggle("🌙 Dark mode", key="dark_mode",
                     help="Turn on for a dark look, turn off for a bright "
                          "look.")
    if dark != base_dark:      # only needed when it differs from the default
        css = THEME_CSS
        for name, value in THEME_COLORS["dark" if dark else "light"].items():
            css = css.replace(f"__{name}__", value)
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


# ============================================================
# PART 6: LOGIN PAGE
# ============================================================
def show_login_page():
    banner("Plan your appliance timings and keep your home within its "
           "sanctioned load.")
    theme_switch()
    left, right = st.columns([1.1, 1], gap="large")

    with left:
        st.markdown(
            '<div class="feature-box"><h3>Why use it?</h3>'
            '<div class="feature">⚡ Lower the highest power your home '
            'uses at one time</div>'
            '<div class="feature">📊 11 graph types, including pie, donut '
            'and timeline</div>'
            '<div class="feature">📄 Download your report and timetable as '
            'a PDF</div>'
            '<div class="feature">🕘 Every report is saved to your account '
            'history</div></div>',
            unsafe_allow_html=True)

    with right:
        tab_login, tab_signup = st.tabs(["🔑 Login", "📝 Create account"])

        with tab_login:
            with st.form("login_form"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                go = st.form_submit_button("Login", type="primary",
                                           width="stretch")
            if go:
                username = username.strip().lower()
                if check_login(username, password):
                    st.session_state.user = username
                    st.session_state.appliances = load_user_appliances(
                        username)
                    st.session_state.result = None
                    st.rerun()
                else:
                    st.error("Wrong username or password.")

        with tab_signup:
            with st.form("signup_form"):
                new_user = st.text_input(
                    "Choose a username",
                    help="3 to 20 letters, numbers or underscores.")
                new_pass = st.text_input("Choose a password",
                                         type="password",
                                         help="At least 6 characters.")
                new_pass2 = st.text_input("Type the password again",
                                          type="password")
                make = st.form_submit_button("Create account",
                                             type="primary",
                                             width="stretch")
            if make:
                new_user = new_user.strip().lower()
                if not re.fullmatch(r"[a-z0-9_]{3,20}", new_user):
                    st.error("Username must be 3 to 20 letters, numbers "
                             "or underscores.")
                elif len(new_pass) < 6:
                    st.error("Password must have at least 6 characters.")
                elif new_pass != new_pass2:
                    st.error("The two passwords do not match.")
                elif not create_user(new_user, new_pass):
                    st.error("That username is already taken.")
                else:
                    st.success("Account created! Now open the Login tab.")
    footer()


if "user" not in st.session_state:
    st.session_state.user = None

if not st.session_state.user:
    show_login_page()
    st.stop()

# ============================================================
# PART 7: THE MAIN APP (only after login)
# ============================================================
if "appliances" not in st.session_state:
    st.session_state.appliances = load_user_appliances(st.session_state.user)
if "result" not in st.session_state:
    st.session_state.result = None

banner("Find better times to run your appliances, so your home never "
       "draws too much power at once.")
steps_strip()
st.markdown(
    '<div class="mobile-hint">☰ On a phone, tap the purple menu button at '
    'the top-left to open Settings (days, connection type, kVA).</div>',
    unsafe_allow_html=True)
theme_switch()

# ---------------- SIDEBAR ----------------
st.sidebar.markdown(f"👤 Logged in as **{st.session_state.user}**")
if st.sidebar.button("Logout", width="stretch"):
    for key in ["user", "appliances", "result"]:
        st.session_state.pop(key, None)
    st.rerun()

st.sidebar.divider()
st.sidebar.markdown(
    "**Jump to:**  [Add](#add-appliances) · [Optimize](#optimize) · "
    "[Results](#your-results) · [History](#my-report-history)")
st.sidebar.divider()
st.sidebar.header("⚙️ Settings")
days = int(st.sidebar.number_input(
    "Number of days", 1, 366, 30, 1,
    help="How many days do you want to calculate the energy and bill "
         "for? A normal billing period is about 30 days.",
))
shift_hours = st.sidebar.slider(
    "How far can appliances move? (± hours)", 0.0, 12.0, 2.0, 0.25,
    help="2 hours means an appliance can start up to 2 hours earlier "
         "or 2 hours later than your usual time.",
)
area = st.sidebar.radio(
    "Connection type", AREAS, horizontal=True,
    format_func=lambda a: f"Domestic {a}",
    help="Chooses the electricity slab rates used for the bill.")
sanctioned_kva = float(st.sidebar.number_input(
    "Sanctioned load (kVA)", 0.1, 100.0, 1.2, 0.1, format="%.2f",
    help="The maximum load your connection allows. It is written on your "
         "electricity bill in kVA."))
power_factor = float(st.sidebar.number_input(
    "Power factor", 0.5, 1.0, 1.0, 0.01, format="%.2f",
    help="Appliance ratings are in watts (real power). The app turns your "
         "kVA limit into watts using: watts = kVA x 1000 x power factor. "
         "Keep 1.00 if you are not sure."))
sanctioned = sanctioned_kva * 1000 * power_factor   # the limit in watts

shift_slots = math.ceil(shift_hours * 4)
appliances = st.session_state.appliances


def show_report(res, key):
    """Shows one report (used by the Results tab and the History tab)."""
    limit = res["sanctioned"]
    reduction = res["original_peak"] - res["optimized_peak"]
    items = report_items(res)
    moved = sum(1 for r in res["timetable"]
                if r["What to do"] == "Move to new time")
    kept = len(res["timetable"]) - moved

    if reduction > 0:
        st.success(
            f"Good news! Moving some appliances lowers your highest "
            f"power use from **{res['original_peak']:.0f} W** to "
            f"**{res['optimized_peak']:.0f} W**.")
    else:
        st.info("Your appliances are already well spread out, or the "
                "shifting limit is too small. Try a larger limit in the "
                "sidebar.")

    if res["optimized_peak"] <= limit:
        st.success(f"Within the sanctioned load of {limit_text(res)}.")
    else:
        st.warning(f"Still above the sanctioned load of {limit_text(res)}. "
                   f"Try a larger shifting limit, or mark fewer "
                   f"appliances as fixed.")

    st.markdown(f"🔄 **{moved}** appliance(s) to move   ·   "
                f"✅ **{kept}** stay as they are")

    st.subheader("Peak load")
    p1, p2, p3 = st.columns(3)
    with p1:
        card("Before", f"{res['original_peak']:.0f} W",
             "#EF4444", "#F97316", "Highest power at one time")
    with p2:
        card("After", f"{res['optimized_peak']:.0f} W",
             "#059669", "#10B981", "After rescheduling")
    with p3:
        card("Saved at peak", f"{reduction:.0f} W",
             "#2563EB", "#7C3AED", "Lower is safer")

    st.subheader("Energy and bill")
    e1, e2, e3 = st.columns(3)
    with e1:
        card("Daily energy", f"{res['daily']:.2f} kWh",
             "#0D9488", "#06B6D4")
    with e2:
        card(f"{res['days']}-day energy", f"{res['monthly']:.2f} kWh",
             "#4F46E5", "#6366F1")
    with e3:
        card("Estimated bill", f"Rs. {res['bill']:.2f}",
             "#DB2777", "#F43F5E", f"{tariff_text(res)} slabs")
    st.caption(f"Bill estimate: {tariff_text(res)} slabs, energy charge "
               f"only (no fixed charge, duty or tax). Moving appliances "
               f"lowers the peak load but does not change the total "
               f"units, so the bill stays the same.")

    st.subheader("📈 Graphs")
    kind = st.selectbox("Graph type", GRAPH_TYPES, key=f"graph_{key}")
    draw_graph(res, kind, items)

    st.subheader("Your new timetable")
    table = pd.DataFrame(res["timetable"])
    table["Appliance"] = table["Appliance"].map(
        lambda n: f"{icon(n)} {n}")
    table["What to do"] = table["What to do"].map(
        lambda t: "✅ " + t if t == "Keep as is" else "🔄 " + t)
    st.dataframe(table, hide_index=True, width="stretch")

    st.subheader("📥 Download")
    d1, d2 = st.columns(2)
    file_tag = f"{res['days']}days_{res['id']}"
    d1.download_button(
        "📄 Full report (PDF)",
        data=build_pdf(st.session_state.user, res, True, kind),
        file_name=f"load_report_{file_tag}.pdf",
        mime="application/pdf", type="primary", width="stretch",
        key=f"pdf_full_{key}")
    d2.download_button(
        "🗓️ Timetable only (PDF)",
        data=build_pdf(st.session_state.user, res, False),
        file_name=f"timetable_{file_tag}.pdf",
        mime="application/pdf", width="stretch",
        key=f"pdf_tt_{key}")


def restore_box(username):
    uploaded = st.file_uploader(
        "Restore reports from a backup file (.json)", type="json",
        key="restore_file")
    if uploaded is not None and st.button("♻️ Restore these reports"):
        raw = uploaded.getvalue()
        if len(raw) > 5_000_000:
            st.error("This file is too big.")
        else:
            outcome = restore_history(username, raw)
            if outcome is None:
                st.error("This is not a valid backup file.")
            else:
                added, skipped = outcome
                st.success(f"Restored {added} report(s). "
                           f"{skipped} skipped (already saved or invalid).")
                if added:
                    st.rerun()


# ============================================================
# ONE PAGE: add -> your appliances -> optimize -> results -> history
# ============================================================
current = (tuple(appliances), days, shift_hours, sanctioned_kva,
           power_factor, area)

# ---------------- SECTION 1: ADD APPLIANCES ----------------
st.header("1️⃣ Add your appliances", anchor="add-appliances")

left, right = st.columns(2)
with left:
    name = st.selectbox(
        "Which appliance?", list(APPLIANCES),
        format_func=lambda n: f"{icon(n)} {n}  ({APPLIANCES[n]} W)")
    kind_label = st.selectbox(
        "Can this appliance be moved?", list(KIND_OPTIONS),
        help="Choose 'fixed' for things that must run at a set time, "
             "like a refrigerator or a night light.",
    )
with right:
    watts = st.number_input(
        "Power (W)", 1, 20000, APPLIANCES[name], 5, key=f"watts_{name}",
        help=f"The standard rating is {APPLIANCES[name]} W. Change it if "
             f"your appliance uses a different power. Leave it as it is "
             f"to use the standard rating.")
    st.caption("Standard rating" if watts == APPLIANCES[name]
               else f"Custom value (standard is {APPLIANCES[name]} W)")
    hours = st.number_input("Hours used per day", 0.0, 24.0, 1.0, 0.25)
    start_time = st.time_input("Usual start time", value=time(8, 0),
                               step=900)

b1, b2 = st.columns(2)
if b1.button("➕ Add appliance", type="primary", width="stretch"):
    start_slot = start_time.hour * 4 + start_time.minute // 15
    st.session_state.appliances.append(
        (name, KIND_OPTIONS[kind_label], int(watts),
         hours, start_slot))
    save_user_appliances()
    st.rerun()
if b2.button("✨ Try an example home", width="stretch"):
    st.session_state.appliances = list(EXAMPLE_HOME)
    save_user_appliances()
    st.rerun()

st.divider()

# ---------------- SECTION 2: YOUR APPLIANCES ----------------
st.header("2️⃣ Your appliances", anchor="my-appliances")

if appliances:
    daily_kwh = sum(a[2] * a[3] / 1000 for a in appliances)
    s1, s2, s3, s4 = st.columns(4)
    with s1:
        card("Appliances", str(len(appliances)),
             "#7C3AED", "#A855F7", "added so far")
    with s2:
        card("Connected load", f"{sum(a[2] for a in appliances)} W",
             "#2563EB", "#06B6D4", "if all run together")
    with s3:
        card("Energy per day", f"{daily_kwh:.2f} kWh",
             "#059669", "#10B981")
    with s4:
        card("Sanctioned load", f"{sanctioned_kva:.2f} kVA",
             "#DB2777", "#F97316", f"= {sanctioned:.0f} W at PF "
             f"{power_factor:.2f}")

    rows = [{
        "Appliance": f"{icon(a[0])} {a[0]}",
        "Type": KIND_SHORT[a[1]],
        "Power (W)": a[2],
        "Hours per day": a[3],
        "Usual start": time_text(a[4]),
    } for a in appliances]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    remove_choice = st.selectbox(
        "Remove one appliance",
        range(len(appliances)),
        format_func=lambda i: f"{i + 1}. {appliances[i][0]} "
                              f"(starts {time_text(appliances[i][4])})",
    )
    r1, r2 = st.columns(2)
    if r1.button("🗑️ Remove selected", width="stretch"):
        st.session_state.appliances.pop(remove_choice)
        save_user_appliances()
        st.rerun()
    if r2.button("Clear all", width="stretch"):
        st.session_state.appliances = []
        save_user_appliances()
        st.rerun()
else:
    st.info("No appliances yet. Add one above, or click "
            "**Try an example home**.")

st.divider()

# ---------------- SECTION 3: OPTIMIZE ----------------
st.header("3️⃣ Optimize", anchor="optimize")
st.write("Happy with your list and the settings in the sidebar? "
         "Click the button. Your results will appear **below**, so just "
         "scroll down.")

if st.button("🚀 Optimize my schedule", type="primary", width="stretch",
             disabled=not appliances):
    original_load = [0.0] * SLOTS
    for a in appliances:
        change_load(original_load, a, a[4])
    optimized_load, schedule = optimize_schedule(
        appliances, shift_slots, sanctioned)
    daily, monthly = calculate_energy(appliances, days)
    st.session_state.result = {
        "sig": current,
        "id": os.urandom(4).hex(),
        "created": datetime.now().strftime("%d %b %Y, %H:%M"),
        "original_load": original_load,
        "optimized_load": optimized_load,
        "original_peak": max(original_load),
        "optimized_peak": max(optimized_load),
        "daily": daily,
        "monthly": monthly,
        "bill": calculate_bill(monthly, area),
        "timetable": make_timetable(appliances, schedule),
        "days": days,
        "shift_hours": shift_hours,
        "sanctioned": sanctioned,
        "sanctioned_kva": sanctioned_kva,
        "power_factor": power_factor,
        "area": area,
    }
    add_history(st.session_state.user, st.session_state.result)
    st.toast("Done! Scroll down to see your results ⬇️")

res = st.session_state.result
results_ready = res is not None and res["sig"] == current

if results_ready:
    st.success("Your results are ready.  [⬇️ Jump to my results]"
               "(#your-results)")
elif res is not None:
    st.warning("Your appliances or settings changed. Click **Optimize my "
               "schedule** again to update the results.")

# ---------------- SECTION 4: RESULTS (same page) ----------------
if results_ready:
    st.divider()
    st.header("📊 Your results", anchor="your-results")
    st.caption(f"Saved to your history on {res['created']}")
    show_report(res, "now")

# ---------------- SECTION 5: HISTORY ----------------
st.divider()
st.header("🕘 My report history", anchor="my-report-history")

username = st.session_state.user
history = load_history(username)

if not history:
    st.info("No saved reports yet. Every time you click **Optimize my "
            "schedule**, the report is saved here automatically.")
    with st.expander("♻️ Restore from a backup file"):
        restore_box(username)
else:
    savings = [h["original_peak"] - h["optimized_peak"] for h in history]
    h1, h2, h3 = st.columns(3)
    with h1:
        card("Reports saved", str(len(history)),
             "#7C3AED", "#A855F7", f"latest {MAX_HISTORY} are kept")
    with h2:
        card("Best peak saving", f"{max(savings):.0f} W",
             "#059669", "#10B981")
    with h3:
        card("Average saving", f"{sum(savings) / len(savings):.0f} W",
             "#2563EB", "#06B6D4")

    st.caption("The newest report is at the top.")

    table = pd.DataFrame([{
        "Date": h["created"],
        "Days": h["days"],
        "Area": h.get("area", "-"),
        "Peak before (W)": round(h["original_peak"]),
        "Peak after (W)": round(h["optimized_peak"]),
        "Saved (W)": round(h["original_peak"] - h["optimized_peak"]),
        "Moved": sum(1 for r in h["timetable"]
                     if r["What to do"] == "Move to new time"),
        "Bill (Rs.)": round(h["bill"], 2),
    } for h in history])
    st.dataframe(table, hide_index=True, width="stretch")

    with st.expander("💾 Save a copy of my history"):
        c1, c2 = st.columns(2)
        c1.download_button(
            "⬇️ Summary table (CSV)",
            data=table.to_csv(index=False).encode("utf-8"),
            file_name="my_report_history.csv", mime="text/csv",
            width="stretch")
        c2.download_button(
            "⬇️ Full backup (JSON)",
            data=json.dumps(history, indent=2).encode("utf-8"),
            file_name="my_report_history_backup.json",
            mime="application/json", type="primary", width="stretch")
        st.caption("Keep the backup file safe. If your history is ever "
                   "lost, upload the backup below to get it back.")
        restore_box(username)

    labels = {
        h["id"]: f"{h['created']}  |  {h['days']} days  |  "
                 f"{h['original_peak']:.0f} W to "
                 f"{h['optimized_peak']:.0f} W"
        for h in history}
    chosen_id = st.selectbox(
        "Open an older report (you can type to search)",
        [h["id"] for h in history],
        format_func=lambda i: labels[i])
    chosen = next(h for h in history if h["id"] == chosen_id)

    with st.expander(f"📂 Report from {chosen['created']}"):
        show_report(chosen, f"h_{chosen_id}")
        if st.button("🗑️ Delete this report", key=f"del_{chosen_id}"):
            delete_history_item(username, chosen_id)
            st.rerun()

    with st.expander("Delete all my history"):
        sure = st.checkbox("Yes, I want to delete all saved reports")
        if st.button("Delete everything", disabled=not sure):
            clear_history(username)
            st.rerun()

footer()
