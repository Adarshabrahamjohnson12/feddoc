from datetime import date
from hashlib import sha256

import streamlit as st

from certificate_extraction import read_certificate
from image_extraction import read_certificate_image


st.set_page_config(page_title="Deceased Claim Application", layout="wide")

STEPS = ("Claim details", "Upload documents", "Review")
UPLOAD_LIMIT = 5 * 1024 * 1024
FILE_TYPES = ("pdf", "jpg", "jpeg", "png")
REQUIRED_CERTIFICATE_FIELDS = (
    "Document type",
    "Registration number",
    "Date of death",
    "Name of deceased",
)

st.session_state.setdefault("step", 0)
st.session_state.setdefault("details", {})


def go_to(step):
    st.session_state.step = step
    st.rerun()


def claim_details():
    saved = st.session_state.details

    def field(label, key):
        return st.text_input(label + " *", value=saved.get(key, "")).strip()

    def calendar(label, key):
        return st.date_input(
            label + " *",
            value=saved.get(key),
            min_value=date(1900, 1, 1),
            max_value=date.today(),
            format="DD/MM/YYYY",
        )

    with st.form("claim_details"):
        st.subheader("Deceased person details")
        name, age = st.columns(2)
        with name:
            full_name = field("Full name", "full_name")
        with age:
            age_at_death = st.number_input(
                "Age at death *", min_value=0, step=1, value=saved.get("age_at_death")
            )

        st.subheader("Death certificate information")
        left, right = st.columns(2)
        with left:
            death_date = calendar("Date of death", "death_date")
            place = field("Place of death", "place")
            number = field("Death certificate number", "certificate_number")
        with right:
            issue_date = calendar("Certificate issue date", "issue_date")
            authority = field("Issuing authority", "issuing_authority")

        st.subheader("Address details")
        address = field("Address", "address")
        district_col, state_col = st.columns(2)
        with district_col:
            district = field("District", "district")
            pincode = field("Pincode", "pincode")
        with state_col:
            state = field("State", "state")
            country = field("Country", "country")

        submitted = st.form_submit_button("Continue to uploads", type="primary")
        skipped = st.form_submit_button("Dev: Skip to uploads")

    if submitted or skipped:
        details = {
            "full_name": full_name,
            "age_at_death": age_at_death,
            "death_date": death_date,
            "place": place,
            "certificate_number": number,
            "issue_date": issue_date,
            "issuing_authority": authority,
            "address": address,
            "district": district,
            "state": state,
            "pincode": pincode,
            "country": country,
        }
        if skipped:
            st.session_state.details = details
            go_to(1)
        if any(value is None or value == "" for value in details.values()):
            st.error("Complete all required claim details.")
        elif len(pincode) != 6 or not pincode.isascii() or not pincode.isdecimal():
            st.error("Enter a six-digit pincode.")
        elif issue_date < death_date:
            st.error("The certificate issue date must be on or after the date of death.")
        else:
            st.session_state.details = details
            go_to(1)


def save_upload(widget_key):
    st.session_state.certificate = st.session_state[widget_key]


def remove_upload():
    st.session_state.pop("certificate", None)
    st.session_state.pop("certificate_fields", None)
    st.session_state.upload_revision += 1


def show_certificate_analysis(certificate):
    data = certificate.getvalue()
    fingerprint = sha256(data).digest()
    cached = st.session_state.get("certificate_fields")
    if cached is None or cached[0] != fingerprint or not cached[2]:
        with st.spinner("Reading certificate locally…"):
            reader = read_certificate if data.startswith(b"%PDF-") else read_certificate_image
            cached = (fingerprint, *reader(data))
            st.session_state.certificate_fields = cached
    _, message, fields = cached
    fields = {
        ("Name of deceased" if field == "Deceased person’s name" else field): value
        for field, value in fields.items()
    }
    ordered_fields = dict.fromkeys(REQUIRED_CERTIFICATE_FIELDS)
    ordered_fields.update(fields)
    with st.container(border=True):
        st.subheader("Extracted certificate details")
        if any(not (fields.get(field) or "").strip() for field in REQUIRED_CERTIFICATE_FIELDS):
            st.warning("Parsing failed, reccommended for manual verification")
        st.caption(f"{message} {len(fields)} fields extracted.")
        st.table([
            {"Field": field, "Read from certificate": value or "—"}
            for field, value in ordered_fields.items()
        ])


def upload_documents():
    st.subheader("Death certificate")
    st.caption("PDF, JPG or PNG. Maximum 5 MB per file.")
    st.session_state.setdefault("upload_revision", 0)
    widget_key = f"certificate_uploader_{st.session_state.upload_revision}"
    certificate = st.file_uploader(
        "Death certificate *",
        type=FILE_TYPES,
        max_upload_size=5,
        key=widget_key,
        on_change=save_upload,
        args=(widget_key,),
    )
    retained = st.session_state.get("certificate")
    certificate = certificate if certificate is not None else retained

    st.text_input(
        "Certificate number",
        value=st.session_state.details.get("certificate_number", ""),
        disabled=True,
        help="Edit the certificate number in Claim details.",
    )
    valid_upload = certificate is not None and 0 < certificate.size <= UPLOAD_LIMIT
    if valid_upload:
        st.success("Certificate file selected.")
        st.text(certificate.name)
        show_certificate_analysis(certificate)
        st.button("Remove certificate", on_click=remove_upload)
    elif certificate is not None:
        st.error("Choose a non-empty file no larger than 5 MB.")

    back, forward = st.columns(2)
    if back.button("Back to claim details"):
        go_to(0)
    if forward.button("Continue to review", type="primary", disabled=not valid_upload):
        go_to(2)
    if st.button("Dev: Skip to review"):
        go_to(2)


def review():
    details = st.session_state.details
    death_date = details.get("death_date")
    issue_date = details.get("issue_date")
    certificate = st.session_state.get("certificate")
    st.subheader("Claim summary")
    rows = [
        ("Full name", details.get("full_name")),
        ("Age at death", details.get("age_at_death")),
        ("Date of death", death_date.strftime("%d/%m/%Y") if death_date else None),
        ("Place of death", details.get("place")),
        ("Death certificate number", details.get("certificate_number")),
        ("Certificate issue date", issue_date.strftime("%d/%m/%Y") if issue_date else None),
        ("Issuing authority", details.get("issuing_authority")),
        (
            "Address",
            ", ".join(filter(None, (details.get(key) for key in ("address", "district", "state", "pincode", "country")))),
        ),
        ("Uploaded certificate", certificate.name if certificate else "No file selected"),
    ]
    st.table([
        {"Field": label, "Entered value": "—" if value in (None, "") else str(value)}
        for label, value in rows
    ])
    left, right = st.columns(2)
    if left.button("Edit claim details"):
        go_to(0)
    if right.button("Change certificate"):
        go_to(1)


st.caption("Claim Settlement Portal · Prototype")
st.title("Deceased Claim Application")
st.progress((st.session_state.step + 1) / len(STEPS))
st.caption(f"Step {st.session_state.step + 1} of {len(STEPS)} · {STEPS[st.session_state.step]}")

(claim_details, upload_documents, review)[st.session_state.step]()
