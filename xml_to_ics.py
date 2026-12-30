import json
import os
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

def parse_xmltv_date(date_str):
    # Converte da "20261230150000 +0100" a formato iCalendar "20261230T150000"
    dt = datetime.strptime(date_str.split(' ')[0], "%Y%m%d%H%M%S")
    return dt.strftime("%Y%m%dT%H%M%S")

def escape_ics_text(text):
    # Esegue l'escaping dei caratteri riservati dallo standard RFC 5545 (iCalendar)
    if not text:
        return ""
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )

def load_excluded_words(filepath="filter.json"):
    if not os.path.exists(filepath):
        return []
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
        # Supporta sia una lista diretta ["replica", "studio"] sia un oggetto {"exclude": [...]}
        words = data if isinstance(data, list) else data.get("exclude", [])
        return [w.lower().strip() for w in words if isinstance(w, str) and w.strip()]

excluded_words = load_excluded_words("filter.json")

tree = ET.parse("guide.xml")
root = tree.getroot()

channels = {}
for ch in root.findall("channel"):
    ch_id = ch.get("id")
    display_el = ch.find("display-name")
    ch_name = display_el.text.strip() if display_el is not None and display_el.text else ch_id
    channels[ch_id] = ch_name

ics_lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//SkySportEPG//IT",
    "CALSCALE:GREGORIAN",
    "X-WR-CALNAME:Sky Sport Programmazione",
    "X-WR-TIMEZONE:Europe/Rome",
]

dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

for prog in root.findall("programme"):
    start = parse_xmltv_date(prog.get("start"))
    stop = parse_xmltv_date(prog.get("stop"))
    ch_id = prog.get("channel")
    ch_name = channels.get(ch_id, ch_id)

    title_el = prog.find("title")
    title = title_el.text.strip() if title_el is not None and title_el.text else "Evento Sky Sport"

    subtitle_el = prog.find("sub-title")
    subtitle = subtitle_el.text.strip() if subtitle_el is not None and subtitle_el.text else ""

    categories = [
        cat.text.strip()
        for cat in prog.findall("category")
        if cat is not None and cat.text and cat.text.strip()
    ]
    category_str = ", ".join(categories)

    desc_el = prog.find("desc")
    desc = desc_el.text.strip() if desc_el is not None and desc_el.text else ""

    # Controllo parole escluse (case-insensitive) su titolo, sottotitolo e categoria
    searchable_text = f"{title} {subtitle} {category_str}".lower()
    if any(word in searchable_text for word in excluded_words):
        continue

    # Costruzione descrizione completa
    desc_parts = []
    if subtitle:
        desc_parts.append(f"Evento: {subtitle}")
    if category_str:
        desc_parts.append(f"Categoria: {category_str}")
    if desc:
        desc_parts.append(desc)

    full_description = escape_ics_text("\n".join(desc_parts))
    clean_summary = escape_ics_text(f"{title} [{ch_name}]")
    uid = f"{start}-{ch_id}@skysport-epg"

    ics_lines.extend([
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART;TZID=Europe/Rome:{start}",
        f"DTEND;TZID=Europe/Rome:{stop}",
        f"SUMMARY:{clean_summary}",
        f"DESCRIPTION:{full_description}",
        "END:VEVENT",
    ])

ics_lines.append("END:VCALENDAR")

with open("sky_sport.ics", "w", encoding="utf-8") as f:
    f.write("\n".join(ics_lines))
