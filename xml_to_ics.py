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

def clean_word_list(raw_list):
    if not isinstance(raw_list, list):
        return []
    return [w.lower().strip() for w in raw_list if isinstance(w, str) and w.strip()]

def load_filters(filepath="filter.json"):
    if not os.path.exists(filepath):
        return {}
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
        parsed_filters = {}
        for section_name, rules in data.items():
            if isinstance(rules, dict):
                parsed_filters[section_name] = {
                    "required": clean_word_list(rules.get("required", [])),
                    "include": clean_word_list(rules.get("include", [])),
                    "exclude": clean_word_list(rules.get("exclude", []))
                }
        return parsed_filters

def generate_calendar(root, channels, calendar_name, rules, dtstamp):
    required_words = rules["required"]
    included_words = rules["include"]
    excluded_words = rules["exclude"]

    ics_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SkySportEPG//IT",
        "CALSCALE:GREGORIAN",
        f"NAME:{calendar_name}",
        f"X-WR-CALNAME:{calendar_name}",
        "X-WR-TIMEZONE:Europe/Rome",
    ]

    for prog in root.findall("programme"):
        # Se ci sono parole in "required" (es. per le dirette), scarta a priori i tag <previously-shown />
        if required_words and prog.find("previously-shown") is not None:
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

        # 0. Controllo "required" (in OR) - cerca anche nella descrizione e nel tag <live />
        is_live_tag = prog.find("live") is not None
        if required_words:
            has_required_word = any(word in full_searchable_text for word in required_words)
            if not (is_live_tag or has_required_word):
                continue

        # 1. Controllo "include" (in OR)
        if included_words and not any(word in searchable_text for word in included_words):
            continue

        # 2. Controllo "exclude" (in NOT)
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

    # Crea il nome del file sostituendo gli spazi con underscore
    filename = f"{calendar_name.replace(' ', '_')}.ics"
    with open(filename, "w", encoding="utf-8") as f:
        f.write("\n".join(ics_lines))
    print(f"Generato: {filename} (Calendario: {calendar_name})")

def main():
    filters = load_filters("filter.json")
    if not filters:
        print("Nessun filtro trovato in filter.json")
        return

    tree = ET.parse("guide.xml")
    root = tree.getroot()

    channels = {}
    for ch in root.findall("channel"):
        ch_id = ch.get("id")
        display_el = ch.find("display-name")
        ch_name = display_el.text.strip() if display_el is not None and display_el.text else ch_id
        channels[ch_id] = ch_name

    dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    # Mappatura tra le chiavi di filter.json e i nomi desiderati dei calendari
    calendars_config = {
        "Diretta": "sport TV Diretta",
        "Basket": "basket in TV"
    }

    for filter_key, cal_name in calendars_config.items():
        if filter_key in filters:
            generate_calendar(root, channels, cal_name, filters[filter_key], dtstamp)
        else:
            print(f"Attenzione: sezione '{filter_key}' non trovata in filter.json")

if __name__ == "__main__":
    main()
