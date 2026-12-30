import io
import os
import zipfile
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, UnidentifiedImageError
import streamlit as st

# 300 DPI A4 dimensions (210mm x 297mm)
A4_WIDTH_PX = 2480
A4_HEIGHT_PX = 3508
A4_DPI = 300.0

CARD_WIDTH_PX = 900
CARD_HEIGHT_PX = 1080
PHOTO_SIZE_PX = (800, 800)
MAX_PHOTOS = 500

# 2x2 grid placement on 2480 x 3508 A4 sheet
GRID_MARGIN_X = 270
GRID_MARGIN_Y = 584
GRID_GAP_X = 140
GRID_GAP_Y = 180
GRID_POSITIONS = [
    (GRID_MARGIN_X, GRID_MARGIN_Y),
    (GRID_MARGIN_X + CARD_WIDTH_PX + GRID_GAP_X, GRID_MARGIN_Y),
    (GRID_MARGIN_X, GRID_MARGIN_Y + CARD_HEIGHT_PX + GRID_GAP_Y),
    (GRID_MARGIN_X + CARD_WIDTH_PX + GRID_GAP_X, GRID_MARGIN_Y + CARD_HEIGHT_PX + GRID_GAP_Y),
]

CUT_LINE_COLOR = (195, 195, 195)
SUPPORTED_EXTENSIONS = (".jpg", ".jpeg", ".png")

BG_MAP = {
    "Classic White": (255, 255, 255),
    "Cream Paper": (250, 245, 232),
    "Matte Black": (28, 28, 30),
}
TXT_MAP = {
    "Classic White": (40, 40, 40),
    "Cream Paper": (55, 45, 35),
    "Matte Black": (235, 235, 235),
}


@st.cache_resource
def get_caption_font(size: int = 36) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a clean scalable font for Polaroid captions with a safe fallback."""
    font_candidates = [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\georgia.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for font_path in font_candidates:
        if os.path.exists(font_path):
            try:
                return ImageFont.truetype(font_path, size=size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def create_polaroid_card(
    source_item,
    vintage: bool,
    sharpen: bool,
    bg_color: tuple[int, int, int],
    txt_color: tuple[int, int, int],
    caption_text: str,
) -> Image.Image:
    """Render a single 900x1080 Polaroid card image from an uploaded file or path."""
    with Image.open(source_item) as raw_img:
        img = ImageOps.exif_transpose(raw_img).convert("RGB")

    img = ImageOps.fit(img, PHOTO_SIZE_PX, method=Image.Resampling.LANCZOS)

    if sharpen:
        img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=150, threshold=3))

    if vintage:
        img = ImageEnhance.Color(img).enhance(0.88)
        img = ImageEnhance.Contrast(img).enhance(1.08)

    card = Image.new("RGB", (CARD_WIDTH_PX, CARD_HEIGHT_PX), bg_color)
    card.paste(img, (50, 55))

    draw = ImageDraw.Draw(card)
    draw.rectangle([49, 54, 850, 855], outline=(210, 210, 210), width=2)

    if caption_text:
        font = get_caption_font(36)
        draw.text((450, 955), caption_text, fill=txt_color, anchor="mm", font=font)

    return card


def draw_dashed_line(
    draw: ImageDraw.ImageDraw,
    start: tuple[int, int],
    end: tuple[int, int],
    color: tuple[int, int, int],
    width: int = 2,
    dash: int = 18,
    gap: int = 14,
) -> None:
    """Draw an axis-aligned dashed guide line."""
    x1, y1 = start
    x2, y2 = end
    step = dash + gap
    if x1 == x2:
        for y in range(min(y1, y2), max(y1, y2), step):
            draw.line([(x1, y), (x1, min(y + dash, max(y1, y2)))], fill=color, width=width)
    elif y1 == y2:
        for x in range(min(x1, x2), max(x1, x2), step):
            draw.line([(x, y1), (min(x + dash, max(x1, x2)), y1)], fill=color, width=width)


def render_a4_sheet(cards: list[Image.Image]) -> Image.Image:
    """Compose up to 4 Polaroid cards onto a 300 DPI A4 sheet with light gray cut lines."""
    sheet = Image.new("RGB", (A4_WIDTH_PX, A4_HEIGHT_PX), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)

    x_edges: set[int] = set()
    y_edges: set[int] = set()

    for idx, card in enumerate(cards[:4]):
        x, y = GRID_POSITIONS[idx]
        sheet.paste(card, (x, y))
        draw.rectangle(
            [x - 1, y - 1, x + CARD_WIDTH_PX, y + CARD_HEIGHT_PX],
            outline=CUT_LINE_COLOR,
            width=2,
        )
        x_edges.add(x - 1)
        x_edges.add(x + CARD_WIDTH_PX)
        y_edges.add(y - 1)
        y_edges.add(y + CARD_HEIGHT_PX)

    # Extend dashed cut guides into outer margins so sheets align cleanly on a paper trimmer
    tick_len = 120
    for x_edge in sorted(x_edges):
        draw_dashed_line(draw, (x_edge, max(40, GRID_MARGIN_Y - tick_len)), (x_edge, GRID_MARGIN_Y - 12), CUT_LINE_COLOR)
        bottom_y = GRID_MARGIN_Y + 2 * CARD_HEIGHT_PX + GRID_GAP_Y
        draw_dashed_line(draw, (x_edge, bottom_y + 12), (x_edge, min(A4_HEIGHT_PX - 40, bottom_y + tick_len)), CUT_LINE_COLOR)

    for y_edge in sorted(y_edges):
        draw_dashed_line(draw, (max(40, GRID_MARGIN_X - tick_len), y_edge), (GRID_MARGIN_X - 12, y_edge), CUT_LINE_COLOR)
        right_x = GRID_MARGIN_X + 2 * CARD_WIDTH_PX + GRID_GAP_X
        draw_dashed_line(draw, (right_x + 12, y_edge), (min(A4_WIDTH_PX - 40, right_x + tick_len), y_edge), CUT_LINE_COLOR)

    return sheet


def encode_jpeg_bytes(img: Image.Image, quality: int = 92, dpi: tuple[int, int] | None = None) -> bytes:
    """Encode a PIL Image into baseline JPEG bytes."""
    buf = io.BytesIO()
    save_kwargs: dict[str, object] = {
        "format": "JPEG",
        "quality": quality,
        "progressive": False,
    }
    if dpi is not None:
        save_kwargs["dpi"] = dpi
    img.save(buf, **save_kwargs)
    return buf.getvalue()


def build_pdf_from_jpegs(
    jpeg_pages: list[bytes],
    width_px: int = A4_WIDTH_PX,
    height_px: int = A4_HEIGHT_PX,
    dpi: float = A4_DPI,
) -> bytes:
    """Build a standard multi-page PDF 1.4 directly from baseline JPEG page streams."""
    page_w_pt = width_px * 72.0 / dpi
    page_h_pt = height_px * 72.0 / dpi
    num_pages = len(jpeg_pages)
    total_objs = 2 + num_pages * 3

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0] * (total_objs + 1)

    def write_obj(obj_id: int, body: bytes) -> None:
        offsets[obj_id] = out.tell()
        out.write(f"{obj_id} 0 obj\n".encode("ascii"))
        out.write(body)
        out.write(b"\nendobj\n")

    write_obj(1, b"<< /Type /Catalog /Pages 2 0 R >>")

    kids = " ".join(f"{3 + i * 3} 0 R" for i in range(num_pages))
    write_obj(2, f"<< /Type /Pages /Kids [{kids}] /Count {num_pages} >>".encode("ascii"))

    for i, jpeg_bytes in enumerate(jpeg_pages):
        page_id = 3 + i * 3
        contents_id = 4 + i * 3
        img_id = 5 + i * 3

        page_dict = (
            f"<< /Type /Page /Parent 2 0 R "
            f"/MediaBox [0 0 {page_w_pt:.2f} {page_h_pt:.2f}] "
            f"/Resources << /ProcSet [/PDF /ImageC] /XObject << /Im0 {img_id} 0 R >> >> "
            f"/Contents {contents_id} 0 R >>"
        ).encode("ascii")
        write_obj(page_id, page_dict)

        content_stream = f"q {page_w_pt:.2f} 0 0 {page_h_pt:.2f} 0 0 cm /Im0 Do Q\n".encode("ascii")
        contents_body = (
            f"<< /Length {len(content_stream)} >>\nstream\n".encode("ascii")
            + content_stream
            + b"\nendstream"
        )
        write_obj(contents_id, contents_body)

        img_header = (
            f"<< /Type /XObject /Subtype /Image "
            f"/Width {width_px} /Height {height_px} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 "
            f"/Filter /DCTDecode /Length {len(jpeg_bytes)} >>\nstream\n"
        ).encode("ascii")
        write_obj(img_id, img_header + jpeg_bytes + b"\nendstream")

    xref_offset = out.tell()
    out.write(f"xref\n0 {total_objs + 1}\n".encode("ascii"))
    out.write(b"0000000000 65535 f \n")
    for obj_id in range(1, total_objs + 1):
        out.write(f"{offsets[obj_id]:010d} 00000 n \n".encode("ascii"))

    trailer = (
        f"trailer\n<< /Size {total_objs + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode("ascii")
    out.write(trailer)
    return out.getvalue()


def make_unique_zip_name(original_name: str, seen_counts: dict[str, int]) -> str:
    """Generate a unique Polaroid filename for the ZIP archive."""
    stem = os.path.splitext(os.path.basename(original_name))[0]
    candidate = f"{stem}_polaroid.jpg"
    count = seen_counts.get(candidate, 0) + 1
    seen_counts[candidate] = count
    if count == 1:
        return candidate
    return f"{stem}_polaroid_{count}.jpg"


def collect_sources(mode: str, uploaded_files: list, folder_path: str) -> list[tuple[str, object]]:
    """Collect up to MAX_PHOTOS image sources from uploads or a local directory."""
    if mode == "Upload Photos":
        return [(f.name, f) for f in uploaded_files[:MAX_PHOTOS]]

    if not folder_path or not os.path.isdir(folder_path):
        return []

    sources: list[tuple[str, object]] = []
    for filename in sorted(os.listdir(folder_path)):
        full_path = os.path.join(folder_path, filename)
        if os.path.isfile(full_path) and filename.lower().endswith(SUPPORTED_EXTENSIONS):
            sources.append((filename, full_path))
            if len(sources) >= MAX_PHOTOS:
                break
    return sources


def generate_outputs(
    sources: list[tuple[str, object]],
    vintage: bool,
    sharpen: bool,
    bg_color: tuple[int, int, int],
    txt_color: tuple[int, int, int],
    caption_text: str,
) -> dict[str, object]:
    """Process Polaroids, stream them into a ZIP and 300 DPI A4 PDF, and capture previews."""
    total = len(sources)
    progress = st.progress(0.0, text="Processing photos...")

    zip_buffer = io.BytesIO()
    seen_names: dict[str, int] = {}
    previews: list[tuple[str, bytes]] = []
    batch_cards: list[Image.Image] = []
    pdf_pages_jpeg: list[bytes] = []
    page1_preview_bytes: bytes | None = None
    skipped_files: list[str] = []
    created_count = 0

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for idx, (name, item) in enumerate(sources):
            try:
                card = create_polaroid_card(
                    source_item=item,
                    vintage=vintage,
                    sharpen=sharpen,
                    bg_color=bg_color,
                    txt_color=txt_color,
                    caption_text=caption_text,
                )
            except (OSError, UnidentifiedImageError):
                skipped_files.append(name)
                progress.progress((idx + 1) / total, text=f"Processed {idx + 1}/{total} photos...")
                continue

            card_bytes = encode_jpeg_bytes(card, quality=92, dpi=(300, 300))
            zip_name = make_unique_zip_name(name, seen_names)
            zf.writestr(zip_name, card_bytes)
            created_count += 1

            if len(previews) < 4:
                previews.append((zip_name, card_bytes))

            batch_cards.append(card)
            if len(batch_cards) == 4:
                sheet = render_a4_sheet(batch_cards)
                sheet_jpeg = encode_jpeg_bytes(sheet, quality=90, dpi=(300, 300))
                pdf_pages_jpeg.append(sheet_jpeg)
                if page1_preview_bytes is None:
                    preview_img = sheet.resize((1240, 1754), Image.Resampling.LANCZOS)
                    page1_preview_bytes = encode_jpeg_bytes(preview_img, quality=90)
                batch_cards.clear()

            progress.progress((idx + 1) / total, text=f"Processed {idx + 1}/{total} photos...")

        if batch_cards:
            sheet = render_a4_sheet(batch_cards)
            sheet_jpeg = encode_jpeg_bytes(sheet, quality=90, dpi=(300, 300))
            pdf_pages_jpeg.append(sheet_jpeg)
            if page1_preview_bytes is None:
                preview_img = sheet.resize((1240, 1754), Image.Resampling.LANCZOS)
                page1_preview_bytes = encode_jpeg_bytes(preview_img, quality=90)
            batch_cards.clear()

    progress.empty()
    pdf_bytes = build_pdf_from_jpegs(pdf_pages_jpeg) if pdf_pages_jpeg else b""

    return {
        "count": created_count,
        "page_count": len(pdf_pages_jpeg),
        "previews": previews,
        "page1_preview": page1_preview_bytes,
        "zip_bytes": zip_buffer.getvalue(),
        "pdf_bytes": pdf_bytes,
        "skipped": skipped_files,
    }


def main() -> None:
    st.set_page_config(page_title="Polaroid Maker", layout="wide")
    st.title("📸 Bulk Polaroid Photo Maker")
    st.write("Turn up to 500 photos into classic Polaroids and print-ready 300 DPI A4 sheets in seconds.")

    st.sidebar.header("Polaroid Settings")
    mode = st.sidebar.radio(
        "Choose Input Method:",
        ["Upload Photos", "Local Folder Path (Best for 100-500 photos)"],
    )
    vintage = st.sidebar.checkbox("Apply Warm Vintage Tone", value=True)
    sharpen = st.sidebar.checkbox("Enhance & Sharpen Slightly Blurry Photos", value=False)
    frame_color = st.sidebar.selectbox("Frame Color:", ["Classic White", "Cream Paper", "Matte Black"])
    caption_text = st.sidebar.text_input("Optional Bottom Caption:", placeholder="e.g., Summer 2026").strip()

    bg_color = BG_MAP[frame_color]
    txt_color = TXT_MAP[frame_color]

    uploaded_files: list = []
    folder_path = ""
    if mode == "Upload Photos":
        uploaded_files = st.file_uploader(
            "Upload up to 500 photos (JPG/PNG):",
            type=["jpg", "jpeg", "png"],
            accept_multiple_files=True,
        )
    else:
        raw_path = st.text_input(
            "Paste Folder Path containing photos:",
            placeholder=r"C:\Users\User\Pictures\Trip",
        )
        folder_path = raw_path.strip().strip('"').strip()

    if st.button("✨ Generate Polaroids"):
        sources = collect_sources(mode, uploaded_files, folder_path)
        if not sources:
            st.warning("No valid photos found! Please upload images or check your folder path.")
            st.stop()

        st.session_state.pop("generated", None)
        st.session_state["generated"] = generate_outputs(
            sources=sources,
            vintage=vintage,
            sharpen=sharpen,
            bg_color=bg_color,
            txt_color=txt_color,
            caption_text=caption_text,
        )

    generated = st.session_state.get("generated")
    if generated and generated["count"] > 0:
        st.success(
            f"Done! Created {generated['count']} Polaroids across {generated['page_count']} print-ready A4 sheet(s)."
        )

        if generated["skipped"]:
            st.warning(
                f"Skipped {len(generated['skipped'])} unreadable file(s): {', '.join(generated['skipped'][:10])}"
            )

        dl_col1, dl_col2 = st.columns(2)
        with dl_col1:
            st.download_button(
                "⬇️ Download All Polaroids (ZIP)",
                data=generated["zip_bytes"],
                file_name="polaroids.zip",
                mime="application/zip",
                width="stretch",
            )
        with dl_col2:
            st.download_button(
                "📄 Download Print-Ready A4 PDF (300 DPI)",
                data=generated["pdf_bytes"],
                file_name="polaroids_a4_300dpi.pdf",
                mime="application/pdf",
                width="stretch",
            )

        st.subheader("Polaroid Preview")
        previews = generated["previews"]
        cols = st.columns(len(previews))
        for i, (fname, fdata) in enumerate(previews):
            cols[i].image(fdata, caption=fname, width="stretch")

        if generated["page1_preview"] is not None:
            st.subheader(f"A4 Print Sheet Preview (Page 1 of {generated['page_count']})")
            sheet_col, _ = st.columns([1, 1])
            with sheet_col:
                st.image(
                    generated["page1_preview"],
                    caption="300 DPI A4 Sheet (2x2 Grid with Light Gray Cut Lines)",
                    width="stretch",
                )
    elif generated and generated["count"] == 0:
        st.warning("No readable images could be processed.")


if __name__ == "__main__":
    main()
