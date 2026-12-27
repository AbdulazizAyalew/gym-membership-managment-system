"""Minimal dependency-free PDF 1.4 writer for the admin membership report."""
from __future__ import annotations

PAGE_WIDTH = 842
PAGE_HEIGHT = 595
MARGIN_X = 40
CONTENT_WIDTH = PAGE_WIDTH - (MARGIN_X * 2)

# (label, x, width)
COLUMNS = (
    ("Member", MARGIN_X, 312),
    ("Plan", MARGIN_X + 320, 96),
    ("Status", MARGIN_X + 424, 196),
    ("Expiry date", MARGIN_X + 628, 134),
)

ROW_HEIGHT = 22
HEADER_HEIGHT = 24
BOTTOM_LIMIT = 50

DATE_FILTER_RULE = (
    "Date filter: Membership expiry date (expires_on, inclusive, Africa/Addis_Ababa). "
    "Memberships without an expiry date are excluded when a date range is set."
)
EXPIRED_STATUS_RULE = (
    "Derived expired status: Active memberships with expires_on on or before today "
    "(Africa/Addis_Ababa) are reported as Expired."
)


def _encode_pdf_text(text: str) -> bytes:
    cleaned = "".join(ch if ord(ch) >= 32 and ch != "\x7f" else " " for ch in str(text))
    encoded = cleaned.encode("cp1252", errors="replace")
    return (
        encoded
        .replace(b"\\", b"\\\\")
        .replace(b"(", b"\\(")
        .replace(b")", b"\\)")
    )


def _approx_text_width(text: str, font_size: float) -> float:
    total = 0.0
    for ch in text:
        if ch in "ilIj.,:;|!'` ":
            total += 0.28
        elif ch in "frt()-[]/":
            total += 0.35
        elif ch in "MW@#%&":
            total += 0.84
        elif ch.isupper():
            total += 0.66
        else:
            total += 0.53
    return total * font_size


def _fit_text(text: str, max_width: float, font_size: float) -> str:
    value = " ".join(str(text).split())
    if _approx_text_width(value, font_size) <= max_width:
        return value
    ellipsis = "..."
    limit = max(0.0, max_width - _approx_text_width(ellipsis, font_size))
    out = []
    width = 0.0
    for ch in value:
        ch_width = _approx_text_width(ch, font_size)
        if width + ch_width > limit:
            break
        out.append(ch)
        width += ch_width
    return "".join(out).rstrip() + ellipsis


def _rect(x: float, y: float, w: float, h: float, fill: tuple[float, float, float]) -> bytes:
    r, g, b = fill
    return f"{r:.3f} {g:.3f} {b:.3f} rg {x:.1f} {y:.1f} {w:.1f} {h:.1f} re f\n".encode("ascii")


def _stroke_rect(x: float, y: float, w: float, h: float, stroke: tuple[float, float, float], width: float = 0.7) -> bytes:
    r, g, b = stroke
    return f"{width:.2f} w {r:.3f} {g:.3f} {b:.3f} RG {x:.1f} {y:.1f} {w:.1f} {h:.1f} re S\n".encode("ascii")


def _line(x1: float, y1: float, x2: float, y2: float, stroke: tuple[float, float, float], width: float = 0.5) -> bytes:
    r, g, b = stroke
    return f"{width:.2f} w {r:.3f} {g:.3f} {b:.3f} RG {x1:.1f} {y1:.1f} m {x2:.1f} {y2:.1f} l S\n".encode("ascii")


def _text(x: float, y: float, value: str, font: str = "F1", size: float = 9.0,
          color: tuple[float, float, float] = (0.137, 0.149, 0.125)) -> bytes:
    r, g, b = color
    escaped = _encode_pdf_text(value)
    return (
        f"BT /{font} {size:.1f} Tf {r:.3f} {g:.3f} {b:.3f} rg "
        f"{x:.1f} {y:.1f} Td (".encode("ascii") + escaped + b") Tj ET\n"
    )


def _draw_table_header(buf: bytearray, top_y: float) -> float:
    y = top_y - HEADER_HEIGHT
    buf.extend(_rect(MARGIN_X, y, CONTENT_WIDTH, HEADER_HEIGHT, (0.196, 0.298, 0.208)))
    for label, x, _width in COLUMNS:
        buf.extend(_text(x + 8, y + 8, label, font="F2", size=9.0, color=(1.0, 1.0, 1.0)))
    return y


def _draw_row(buf: bytearray, top_y: float, row: dict, shaded: bool) -> float:
    y = top_y - ROW_HEIGHT
    if shaded:
        buf.extend(_rect(MARGIN_X, y, CONTENT_WIDTH, ROW_HEIGHT, (0.969, 0.973, 0.953)))
    buf.extend(_line(MARGIN_X, y, MARGIN_X + CONTENT_WIDTH, y, (0.871, 0.875, 0.835), width=0.5))

    status_text = row["status_label"]
    if row.get("derived_expired"):
        status_text = f"{status_text} (active record)"
    values = (
        row["full_name"],
        row["plan_label"],
        status_text,
        row["expires_on_display"],
    )
    for (_label, x, width), value in zip(COLUMNS, values):
        fitted = _fit_text(value, width - 16, 9.0)
        buf.extend(_text(x + 8, y + 7, fitted, font="F1", size=9.0))
    return y


def _paginate_rows(rows: list[dict]) -> list[list[dict]]:
    first_page_capacity = max(1, int((392 - BOTTOM_LIMIT) // ROW_HEIGHT))
    next_page_capacity = max(1, int((468 - BOTTOM_LIMIT) // ROW_HEIGHT))
    if not rows:
        return [[]]
    pages = [rows[:first_page_capacity]]
    cursor = first_page_capacity
    while cursor < len(rows):
        pages.append(rows[cursor:cursor + next_page_capacity])
        cursor += next_page_capacity
    return pages


def _build_pdf(page_streams: list[bytes]) -> bytes:
    objects: list[bytes] = []

    # 1: Catalog, 2: Pages, 3: Helvetica, 4: Helvetica-Bold
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{5 + (idx * 2) + 1} 0 R" for idx in range(len(page_streams)))
    objects.append(f"<< /Type /Pages /Kids [ {kids} ] /Count {len(page_streams)} >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    for idx, stream in enumerate(page_streams):
        content_obj_id = 5 + (idx * 2)
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
        )
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [ 0 0 {PAGE_WIDTH} {PAGE_HEIGHT} ] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {content_obj_id} 0 R >>"
            ).encode("ascii")
        )

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for obj_id, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{obj_id} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")

    xref_offset = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets:
        out.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)


def render_membership_report_pdf(rows: list[dict], summary: dict, generated_at) -> bytes:
    pages = _paginate_rows(rows)
    total_pages = len(pages)
    generated_label = generated_at.strftime("Generated %Y-%m-%d %H:%M EAT")
    criteria_line = (
        f"Date range: {summary['date_range']}  |  "
        f"Plan: {summary['plan']}  |  "
        f"Status: {summary['status']}  |  "
        f"Matching records: {len(rows)}"
    )

    streams: list[bytes] = []
    for page_index, page_rows in enumerate(pages, start=1):
        buf = bytearray()
        if page_index == 1:
            buf.extend(_rect(MARGIN_X, 507, CONTENT_WIDTH, 54, (0.110, 0.137, 0.114)))
            buf.extend(_text(MARGIN_X + 18, 529, "Gym Membership Report", font="F2", size=18.0, color=(1.0, 1.0, 1.0)))
            gen_x = MARGIN_X + CONTENT_WIDTH - 18 - _approx_text_width(generated_label, 9.0)
            buf.extend(_text(gen_x, 533, generated_label, font="F1", size=9.0, color=(0.855, 0.894, 0.808)))

            buf.extend(_rect(MARGIN_X, 428, CONTENT_WIDTH, 67, (0.941, 0.949, 0.910)))
            buf.extend(_stroke_rect(MARGIN_X, 428, CONTENT_WIDTH, 67, (0.871, 0.875, 0.835)))
            buf.extend(_text(MARGIN_X + 12, 478, _fit_text(criteria_line, CONTENT_WIDTH - 24, 9.5), font="F2", size=9.5))
            buf.extend(_text(MARGIN_X + 12, 460, _fit_text(DATE_FILTER_RULE, CONTENT_WIDTH - 24, 8.3),
                             font="F1", size=8.3, color=(0.373, 0.396, 0.349)))
            buf.extend(_text(MARGIN_X + 12, 444, _fit_text(EXPIRED_STATUS_RULE, CONTENT_WIDTH - 24, 8.3),
                             font="F1", size=8.3, color=(0.373, 0.396, 0.349)))

            y = _draw_table_header(buf, 416)
        else:
            buf.extend(_rect(MARGIN_X, 528, CONTENT_WIDTH, 33, (0.110, 0.137, 0.114)))
            buf.extend(_text(MARGIN_X + 14, 540, "Gym Membership Report (continued)", font="F2", size=12.0, color=(1.0, 1.0, 1.0)))
            gen_x = MARGIN_X + CONTENT_WIDTH - 14 - _approx_text_width(generated_label, 8.5)
            buf.extend(_text(gen_x, 541, generated_label, font="F1", size=8.5, color=(0.855, 0.894, 0.808)))
            buf.extend(_text(MARGIN_X + 2, 510, _fit_text(criteria_line, CONTENT_WIDTH - 4, 8.5),
                             font="F1", size=8.5, color=(0.373, 0.396, 0.349)))
            y = _draw_table_header(buf, 492)

        if not page_rows:
            y -= 28
            buf.extend(_line(MARGIN_X, y, MARGIN_X + CONTENT_WIDTH, y, (0.871, 0.875, 0.835), width=0.5))
            buf.extend(_text(MARGIN_X + 10, y + 10, "No memberships match the selected criteria.",
                             font="F1", size=9.5, color=(0.373, 0.396, 0.349)))
        else:
            for row_idx, row in enumerate(page_rows):
                y = _draw_row(buf, y, row, shaded=(row_idx % 2 == 1))

        footer_left = "Admin-only membership export | Criteria match the on-screen report"
        footer_right = f"Page {page_index} of {total_pages}"
        buf.extend(_text(MARGIN_X, 24, footer_left, font="F1", size=8.0, color=(0.373, 0.396, 0.349)))
        right_x = MARGIN_X + CONTENT_WIDTH - _approx_text_width(footer_right, 8.0)
        buf.extend(_text(right_x, 24, footer_right, font="F1", size=8.0, color=(0.373, 0.396, 0.349)))

        streams.append(bytes(buf))

    return _build_pdf(streams)
