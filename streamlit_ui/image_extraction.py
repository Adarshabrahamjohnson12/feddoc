"""Read printed certificate images with explicitly configured, local OCR."""

from collections import defaultdict
import csv
from io import BytesIO, StringIO
import os
from pathlib import Path
import re
import shutil
import subprocess

from PIL import Image, ImageOps, UnidentifiedImageError


LABELS = re.compile(
    r"\b(?P<label>"
    r"address of (?:the )?deceased at the time of death|address of the\.?|permanent address of (?:the )?deceased|"
    r"(?:aadhaar|uid)(?: number| no\.?)? of (?:the )?(?:deceased|mother|father|husband\s*/\s*wife)|"
    r"(?:mother|father|husband\s*/\s*wife)(?:'s)? (?:uid|aadhaar)(?: number| no\.?)?|"
    r"(?:aadhaar|uid)(?: number| no\.?)?|"
    r"name of (?:the )?(?:deceased|mother|father|spouse|husband\s*/\s*wife)|"
    r"(?:mother|father|husband\s*/\s*wife) name|age of deceased|sex|"
    r"(?:date of (?:death|registration|issue)|last updated on)|place of death|"
    r"registration number|(?:death )?certificate number|issuing authority|remarks(?: \(if any\))?"
    r")(?=\s|[:/]|$)",
    re.IGNORECASE,
)
DATE = re.compile(r"\b\d{1,2}[-/]\d{1,2}[-/]\d{4}\b")


def read_certificate_image(data):
    try:
        with Image.open(BytesIO(data)) as source:
            if source.format not in {"JPEG", "PNG"}:
                return "Choose a JPG or PNG certificate image.", {}
            if source.width * source.height > 24_000_000:
                return "This image is too large to read. Upload a smaller copy.", {}
            image = ImageOps.autocontrast(ImageOps.exif_transpose(source).convert("L"))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return "Could not open this image. Try another copy.", {}

    directory = os.environ.get("BANK_OCR_TESSDATA_DIR")
    if directory and not (Path(directory) / "bank.traineddata").is_file():
        return "The configured bank OCR model is missing bank.traineddata.", {}
    model_args = (
        ["--tessdata-dir", str(Path(directory).resolve()), "-l", "bank"]
        if directory else ["-l", "eng"]
    )
    executable = shutil.which("tesseract")
    if not executable:
        return "Image extraction needs Tesseract installed on this server.", {}

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    def recognize(arguments):
        return subprocess.run(
            [
                executable, "stdin", "stdout", *arguments,
                "--oem", "1", "--psm", "11", "-c", "tessedit_create_tsv=1",
            ],
            input=buffer.getvalue(),
            capture_output=True,
            timeout=45,
            check=False,
        )

    try:
        result = recognize(model_args)
    except subprocess.TimeoutExpired:
        return "Image extraction timed out. Try a clearer or smaller image.", {}
    except OSError:
        return "Could not start the local OCR engine.", {}
    if result.returncode:
        return "Local OCR could not read the image. Check the installed Tesseract models.", {}

    fields = extract_image_fields(result.stdout.decode("utf-8", errors="replace"), image.width)
    government = fields.get("Government", "").upper()
    regional_language = next(
        (language for state, language in (("MAHARASHTRA", "mar"), ("TAMIL NADU", "tam"), ("KERALA", "mal"))
         if state in government),
        None,
    )
    if not directory and regional_language:
        try:
            regional = recognize(["-l", f"eng+{regional_language}"])
        except (subprocess.TimeoutExpired, OSError):
            regional = None
        if regional is not None and regional.returncode == 0:
            bilingual_fields = extract_image_fields(
                regional.stdout.decode("utf-8", errors="replace"), image.width
            )
            fields.update(bilingual_fields)
    if not fields:
        return "Could not extract death certificate fields from this image. Try a clearer copy.", {}
    return "Fields read from the image using local OCR. Review them against the original.", fields


def extract_image_fields(tsv, width):
    groups = defaultdict(list)
    for row in csv.DictReader(StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        if row.get("level") == "5" and row.get("text", "").strip():
            key = tuple(row[column] for column in ("block_num", "par_num", "line_num"))
            groups[key].append(row)

    columns = [[], []]
    header = []
    for words in groups.values():
        words.sort(key=lambda word: int(word["left"]))
        line = " ".join(word["text"].strip() for word in words)
        header.append(line)
        column_break = next(
            (i for i, word in enumerate(words) if int(word["left"]) >= width * 0.51),
            len(words),
        )
        left = " ".join(word["text"].strip() for word in words[:column_break])
        right = " ".join(word["text"].strip() for word in words[column_break:])
        top = min(int(word["top"]) for word in words)
        if left and LABELS.match(right):
            columns[0].append((top, left))
            columns[1].append((top, right))
        else:
            columns[int(not left)].append((top, line))

    if not re.search(r"\bdeath\s+certificate\b", "\n".join(header), re.IGNORECASE):
        return {}

    fields = {"Document type": "Death Certificate"}
    for line in header:
        if re.search(r"\bGovernment of\b", line, re.IGNORECASE):
            fields.setdefault("Government", line)
        if re.search(r"\bDepartment of\b", line, re.IGNORECASE):
            fields.setdefault("Department", line)
        form = re.search(r"\bForm\s*(?:No\.?\s*)?(\d+)\b", line, re.IGNORECASE)
        if form:
            fields.setdefault("Form number", form[1])

    for column in columns:
        column.sort()
        for index, (top, line) in enumerate(column):
            label = LABELS.search(line)
            if not label:
                continue
            field = label["label"].lower().capitalize()
            if field.rstrip(".") == "Address of the":
                field = "Address at time of death"
            value = line[label.end():].strip()
            if ":" in value and not re.match(r"^[A-Z0-9]+[-/]", value, re.IGNORECASE):
                value = value.split(":", 1)[1]
            value = value.strip(" /:.-")
            person = "name" in field.lower()
            if person or field == "Sex":
                value = value.partition("/")[0].strip()
                if not re.fullmatch(r"[A-Z][A-Z .'-]*", value):
                    value = ""
            multiline = field.startswith(("Place ", "Address ", "Permanent address", "Issuing authority"))
            if multiline and not re.match(r"^[A-Za-z0-9]", value):
                value = ""
            if (not value or multiline or person) and field != "Remarks (if any)":
                following = []
                for next_top, next_line in column[index + 1:]:
                    limit = 0.08 if multiline else 0.035
                    if next_top - top > width * limit or LABELS.search(next_line):
                        break
                    if person:
                        name = next_line.partition("/")[0].strip()
                        if re.fullmatch(r"[A-Z][A-Z .'-]*", name) and "/" in next_line:
                            following.append(name)
                        break
                    if multiline:
                        next_line = next_line.partition("/")[0].strip()
                        if not re.match(r"^[A-Za-z0-9]", next_line):
                            continue
                        if re.match(r"^(?:TIME OF DEATH|DECEASED AT THE)\b", next_line, re.IGNORECASE):
                            continue
                    following.append(next_line)
                    if not multiline:
                        break
                value = " ".join([value, *following]).strip()
            if field.startswith("Date of") or field == "Last updated on":
                date = DATE.search(value)
                value = date[0] if date else ""
            elif field == "Age of deceased":
                age = re.match(r"\d{1,3}\s+YEAR", value, re.IGNORECASE)
                value = f"{age[0].split()[0]} years" if age else ""
            elif re.search(r"\b(?:uid|aadhaar)\b", field, re.IGNORECASE):
                identifier = re.fullmatch(r"[\dXx -]+", value)
                value = value if identifier and len(re.sub(r"[ -]", "", value)) == 12 else ""
            elif re.match(r"^\s*/", line[label.end():]) and ":" not in line[label.end():]:
                # A bilingual label may continue after the slash with no value.
                value = value if re.match(r"^[A-Z0-9]", value, re.IGNORECASE | re.ASCII) else ""
            if value:
                fields.setdefault(field, value)
    return fields
