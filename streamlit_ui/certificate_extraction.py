"""Local text-layer extraction for the Kerala certificate layout."""

from contextlib import closing
import re
from threading import Lock

import pypdfium2 as pdfium

PDFIUM_LOCK = Lock()
DATE_PATTERN = r"\b\d{1,2}/\d{1,2}/\d{4}\b"
ADDRESS_PATTERN = r"[A-Z][A-Z0-9 ,./-]+?\bIndia\b"


def read_certificate(data):
    if not data.startswith(b"%PDF-"):
        return "Image uploads require bank-trained OCR. Send this file for manual review.", {}
    fields = {}
    try:
        with PDFIUM_LOCK, pdfium.PdfDocument(data) as document:
            if len(document) != 1:
                return "This PDF layout needs manual review.", {}
            with closing(document[0]) as page, closing(page.get_textpage()) as text:
                page_text = text.get_text_bounded()
                lines = {line.strip().casefold() for line in page_text.splitlines()}
                if "death certificate" not in lines:
                    if lines & {"birth certificate", "marriage certificate"}:
                        return "This appears to be a different type of certificate. Check the uploaded file.", {}
                    return "Could not identify a death certificate from the text layer. Manual review needed.", {}
                if "government of kerala" not in lines:
                    return "Death certificate heading found. This layout needs manual review.", {}
                fields["Document type"] = "Death Certificate"
                fields["Government"] = "Government of Kerala"
                if "department of local self government" in lines:
                    fields["Department"] = "Department of Local Self Government"
                flat_text = " ".join(page_text.split())
                for field, pattern in (
                    ("Form number", r"\bForm No\.?\s*(\d+)"),
                    ("Form rule", r"\bSee Rule\s*(\d+/\d+)"),
                    ("Registration office", r"register for (.+?) of Taluk"),
                    ("Registration taluk", r"of Taluk (.+?) of District"),
                    ("Registration district", r"of District (.+?) of State"),
                    ("Registration state", r"of State (.+?) of Country"),
                    ("Registration country", r"of Country ([A-Za-z]+)"),
                ):
                    match = re.search(pattern, flat_text, re.IGNORECASE)
                    if match:
                        fields[field] = match[1]
                identifiers = {
                    match[1].upper()
                    for line in lines
                    if (match := re.fullmatch(r"no\.?\s*(crdr-[0-9]+-[0-9]{4})", line))
                }
                if len(identifiers) == 1:
                    fields["Death certificate number"] = identifiers.pop()
                width, _ = page.get_size()
                for field, label, pattern in (
                    ("Deceased person’s name", "Name /", None),
                    ("Aadhaar UID of deceased", "Aadhaar UID No/", None),
                    ("Sex", "Sex /", None),
                    ("Age of deceased", "Age of Deceased", None),
                    ("Date of death", "Date of Death /", DATE_PATTERN),
                    ("Place of death", "Place of Death", None),
                    ("Mother’s name", "Name of Mother", None),
                    ("Mother’s Aadhaar UID", "Aadhaar UID No of Mother", None),
                    ("Father’s name", "Name of Father", None),
                    ("Father’s Aadhaar UID", "Aadhaar UID No of Father", None),
                    ("Spouse’s name", "Name of Spouse", None),
                    ("Spouse’s Aadhaar UID", "Aadhaar UID No of the Spouse", None),
                    ("Address at time of death", "Address of the deceased at the time", ADDRESS_PATTERN),
                    ("Permanent address", "Permanent Address of the Deceased", ADDRESS_PATTERN),
                    ("Registration number", "Registration Number /", r"\d+/\d{4}"),
                    ("Registration date", "Date of Registration", DATE_PATTERN),
                    ("Certificate issue date", "Date of Issue", DATE_PATTERN),
                    ("Last updated on", "Last Updated on", DATE_PATTERN),
                ):
                    value = read_kerala_row(text, width, label)
                    if field == "Registration date" and not value:
                        value = read_kerala_row(text, width, "Date Registration")
                    if pattern:
                        match = re.search(pattern, value, re.IGNORECASE)
                        value = match[0].strip() if match else ""
                    else:
                        value = value.splitlines()[-1].partition("/")[0].strip() if value else ""
                    if value:
                        fields[field] = value

                printed_death_date = read_kerala_row(text, width, "Date of Death /")
                written_date = re.search(r"\(([A-Z /-]+)\)", printed_death_date)
                if written_date:
                    fields["Date of death in words"] = written_date[1].strip()

                if any(line.startswith("remarks (if any)") for line in lines):
                    remarks = read_kerala_row(text, width, "Remarks (if any)")
                    fields["Remarks"] = remarks.partition("/")[0].strip() or "(blank)"

                authority = read_kerala_row(text, width, "Issuing Authority")
                if authority:
                    fields["Issuing authority"] = " ".join(authority.partition(":")[2].split())
    except pdfium.PdfiumError:
        return "Could not open this PDF. Try another copy or send it for manual review.", {}
    return "Kerala death certificate layout detected.", fields


def read_kerala_row(text, width, label):
    right_column = label in {"Date of Registration", "Date Registration", "Last Updated on"}
    authority = label == "Issuing Authority"
    with closing(text.search(label, match_case=False)) as search:
        match = search.get_next()
        while match:
            start, length = match
            boxes = [text.get_charbox(index) for index in range(start, start + length)]
            left = min(box[0] for box in boxes) / width
            expected = (0.48, 0.59) if right_column else (0.40, 0.48) if authority else (0.07, 0.15)
            if expected[0] <= left <= expected[1]:
                bottom = min(box[1] for box in boxes)
                top = max(box[3] for box in boxes)
                if authority:
                    return text.get_text_bounded(width * 0.43, bottom - 16, width * 0.96, top + 1)
                if right_column:
                    return text.get_text_bounded(width * 0.65, bottom - 4, width * 0.96, top + 2).strip()
                if "Address" in label:
                    bottom -= 19
                # Registration and issue dates share their rows with a second field.
                right = 0.52 if label in {"Registration Number /", "Date of Issue"} else 0.96
                return text.get_text_bounded(width * 0.30, bottom - 2, width * right, top + 2).strip()
            match = search.get_next()
    return ""
