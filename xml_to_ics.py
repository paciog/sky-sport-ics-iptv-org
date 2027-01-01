import json
import os
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

def parse_xmltv_date(date_str):
    dt = datetime.strptime(date_str.split(' ')[0], "%Y%m%d%H%M%S")
    return dt.strftime("%Y%m%dT%H%M%S")

def escape_ics_text(text):
    if not text:
        return ""
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )

def load_filters(filepath="filter.json"):
    if not os.path.exists(filepath):
        return [], [], []
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
        if isinstance(data, list):
            # Retrocompatibilità se il file contiene solo una lista semplice
            return [], [], [w.lower().strip() for w in data if isinstance(w, str) and w.strip()]
        
        required_raw = data.get("required", [])
        include_raw = data.get("include", [])
        exclude_raw = data.get("exclude", [])
        
        required = [w.lower().strip() for w in required_raw if isinstance(w, str) and w.strip()]
        included = [w.lower().strip() for w in include_raw if isinstance(w, str) and w.strip()]
        excluded = [w.lower().strip() for w in exclude_raw if isinstance(w, str) and w.strip()]
        return required, included, excluded

required_words, included_words, excluded_words = load_filters("filter.json")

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
    "NAME:Sport in TV",
    "X-WR-CALNAME:Sport in TV",
    "X-WR-TIMEZONE:Europe/Rome",
]

dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

for prog in root.findall("programme"):
    # Esclude a priori se è esplicitamente marcato come replica nello standard XMLTV
    if prog.find("previously-shown") is not None:
        continue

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

    # Testi per la ricerca (case-insensitive)
    searchable_text = f"{title} {subtitle} {category_str}".lower()
    full_searchable_text = f"{searchable_text} {desc}".lower()

    # 0. Controllo "required" (in OR): verifica tag <live /> o parole chiave in titolo/sottotitolo/categoria/descrizione
    is_live_tag = prog.find("live") is not None
    if required_words:
        has_required_word = any(word in full_searchable_text for word in required_words)
        if not (is_live_tag or has_required_word):
            continue

    # 1. Mantiene l'evento solo se contiene almeno una parola in "include"
    if included_words and not any(word in searchable_text for word in included_words):
        continue

    # 2. Scarta l'evento se contiene almeno una parola in "exclude"
    if any(word in searchable_text for word in excluded_words):
        continue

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
