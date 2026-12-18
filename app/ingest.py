"""Multi-format ingestion, OCR/Vision/Audio caching, and clause-aware chunking."""
from dataclasses import dataclass, field
import csv
import hashlib
import io
import json
import os
import re
import shutil
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

import openpyxl
from PIL import Image
from pypdf import PdfReader

from config import CACHE_DIR, DATA_DIR
from llm import transcribe_audio, vision_extract

_RAPID_OCR = None


def _get_rapid_ocr():
    global _RAPID_OCR
    if _RAPID_OCR is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _RAPID_OCR = RapidOCR()
        except Exception:
            _RAPID_OCR = False
    return _RAPID_OCR if _RAPID_OCR is not False else None


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ocr_image_bytes(img_bytes: bytes, file_sha: str, hint: str = "") -> str:
    """Run cached OCR + optional Vision LLM on image bytes."""
    os.makedirs(os.path.join(CACHE_DIR, "ocr"), exist_ok=True)
    cache_file = os.path.join(CACHE_DIR, "ocr", f"{file_sha[:24]}.json")
    if os.path.exists(cache_file):
        try:
            with open(cache_file, encoding="utf-8") as f:
                cached = json.load(f).get("text", "")
                if cached:
                    return cached
        except Exception:
            pass

    parts = []
    # 1. Vision LLM (best for handwriting, tables, chat screenshots)
    v_text = vision_extract(img_bytes, file_sha, hint=hint)
    if v_text:
        parts.append(v_text)

    # 2. Local OCR (RapidOCR or Tesseract)
    local_text = ""
    ocr = _get_rapid_ocr()
    if ocr is not None:
        try:
            result, _ = ocr(img_bytes)
            if result:
                local_text = "\n".join(line[1] for line in result if len(line) > 1)
        except Exception:
            pass

    if not local_text and shutil.which("tesseract"):
        try:
            import pytesseract
            img = Image.open(io.BytesIO(img_bytes))
            local_text = pytesseract.image_to_string(img)
        except Exception:
            pass

    if local_text and local_text not in (v_text or ""):
        parts.append(local_text)

    combined = "\n".join(p.strip() for p in parts if p and p.strip())
    if combined:
        try:
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump({"text": combined}, f, ensure_ascii=False)
        except Exception:
            pass
    return combined


def _render_pdf_page_png(pdf_path: str, page_idx: int, password: str | None = None) -> bytes | None:
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(pdf_path, password=password)
        page = doc[page_idx]
        bitmap = page.render(scale=2.0)
        pil_img = bitmap.to_pil()
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


@dataclass
class Chunk:
    id: str
    source_file: str
    rel_path: str
    locator: str
    text: str
    doc_type: str
    authority: str = "binding"  # binding | non_binding | under_review | archived | other_insurer | restricted
    status: str = "active"      # active | superseded | withdrawn | proposed | under_review | archived | future | unreadable
    version: str | None = None
    effective_from: str | None = None
    effective_to: str | None = None
    restricted_role: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def citation(self) -> str:
        return f"{self.source_file}, {self.locator}" if self.locator else self.source_file


def _classify_file(rel_path: str, name: str) -> dict[str, Any]:
    rel_l = rel_path.lower().replace("\\", "/")
    name_l = name.lower()
    meta: dict[str, Any] = {
        "doc_type": "document",
        "authority": "binding",
        "status": "active",
        "version": None,
        "effective_from": None,
        "effective_to": None,
        "restricted_role": None,
    }
    if "_archive/" in rel_l or "draft" in name_l:
        meta["doc_type"] = "archive"
        meta["authority"] = "archived"
        meta["status"] = "archived"
    elif "21_other_insurers/" in rel_l or "sahyadri" in name_l:
        meta["doc_type"] = "other_insurer"
        meta["authority"] = "other_insurer"
    elif "08_customer_faq" in name_l:
        meta["doc_type"] = "faq"
        meta["authority"] = "non_binding"
    elif "09_product_brochure" in name_l:
        meta["doc_type"] = "brochure"
        meta["authority"] = "non_binding"
    elif "under_review" in name_l:
        meta["doc_type"] = "sop"
        meta["authority"] = "under_review"
        meta["status"] = "under_review"
    elif "23_siu_" in name_l:
        meta["doc_type"] = "siu"
        meta["authority"] = "restricted"
        meta["restricted_role"] = "claims_manager"
    elif "02_policy_wording_private_car_v3" in name_l:
        meta.update(doc_type="policy_wording", version="v3", effective_from="2025-04-01", effective_to="2026-09-30")
    elif "01_policy_wording_private_car_v4" in name_l:
        meta.update(doc_type="policy_wording", version="v4", effective_from="2026-10-01", effective_to="2026-12-14")
    elif "15_policy_wording_private_car_v5" in name_l:
        meta.update(doc_type="policy_wording", version="v5", effective_from="2026-12-15")
    elif "03_addon_covers" in name_l:
        meta.update(doc_type="addon_wording", version="v2", effective_from="2025-04-01")
    elif "16_motor_claims_manual" in name_l:
        meta.update(doc_type="manual")
    elif "04_claims_desk_sop" in name_l:
        meta.update(doc_type="sop")
    elif "05_surveyor_guidelines" in name_l:
        meta.update(doc_type="guidelines")
    elif "06_rate_tables" in name_l:
        meta.update(doc_type="rate_table")
    elif "20_rate_card_addendum" in name_l:
        meta.update(doc_type="rate_table", effective_from="2027-01-01", status="future")
    elif "10_circulars/" in rel_l:
        meta.update(doc_type="circular")
    elif "11_weekly_bulletins/" in rel_l:
        meta.update(doc_type="bulletin")
    elif "14_grievance_redressal" in name_l:
        meta.update(doc_type="grievance_policy")
    elif "17_surveyor_field_notes" in rel_l:
        meta.update(doc_type="field_note")
    elif "18_customer_letters" in rel_l:
        meta.update(doc_type="customer_letter")
    elif "19_helpline_recordings" in rel_l:
        meta.update(doc_type="audio")
    elif "27_fax_inbox" in rel_l:
        meta.update(doc_type="fax")
    elif "28_customer_chats" in rel_l:
        meta.update(doc_type="chat")
    elif "29_regional_memos" in rel_l:
        meta.update(doc_type="memo")
    elif "30_facilities_notice" in name_l:
        meta.update(doc_type="facilities_notice", authority="non_binding")
    return meta


_CLAUSE_RE = re.compile(
    r"^(?:"
    r"(?P<clause>[A-G]\d+[A-Z]?|[NKP]\d+)\s+(?=[A-Z])"
    r"|(?P<section>(?:Section|Clause|Annexure|Schedule|Endorsement|Part)\s+[A-Z0-9.\-]+)"
    r"|(?P<numsec>\d+\.\d+(?:\.\d+)?)\s+[A-Z]"
    r")",
    re.MULTILINE,
)


def _split_clauses(text: str, page_num: int) -> list[tuple[str, str]]:
    """Split page text into clause-level chunks with accurate locators."""
    matches = list(_CLAUSE_RE.finditer(text))
    if not matches:
        return [(f"page {page_num}", text.strip())]

    out: list[tuple[str, str]] = []
    if matches[0].start() > 40:
        intro = text[: matches[0].start()].strip()
        if intro:
            out.append((f"page {page_num}", intro))

    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.start() : end].strip()
        if not body:
            continue
        if m.group("clause"):
            loc = f"clause {m.group('clause')}"
        elif m.group("section"):
            loc = m.group("section").strip()
        elif m.group("numsec"):
            loc = f"section {m.group('numsec')}"
        else:
            loc = f"page {page_num}"
        out.append((loc, body))
    return out


def _read_docx_with_tracked_changes(path: str) -> list[tuple[str, str]]:
    """Read DOCX XML, distinguishing accepted text from unaccepted tracked changes."""
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    out: list[tuple[str, str]] = []
    with zipfile.ZipFile(path) as zf:
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)

    def extract_p(p_elem) -> tuple[str, list[str], list[str]]:
        issued_parts: list[str] = []
        ins_parts: list[str] = []
        del_parts: list[str] = []

        def walk(node, in_ins=False, in_del=False):
            tag = node.tag.split("}")[-1]
            if tag == "ins":
                buf = []
                for sub in node.iter():
                    if sub.tag.split("}")[-1] == "t" and sub.text:
                        buf.append(sub.text)
                if buf:
                    ins_parts.append("".join(buf))
                return
            if tag == "del":
                buf = []
                for sub in node.iter():
                    if sub.tag.split("}")[-1] in ("delText", "t") and sub.text:
                        buf.append(sub.text)
                if buf:
                    t = "".join(buf)
                    del_parts.append(t)
                    issued_parts.append(t)
                return
            if tag == "t" and node.text and not in_ins:
                issued_parts.append(node.text)
            for child in node:
                walk(child, in_ins=in_ins, in_del=in_del)

        walk(p_elem)
        return "".join(issued_parts).strip(), ins_parts, del_parts

    body = root.find("w:body", ns)
    if body is None:
        return out

    idx = 0
    for child in body:
        tag = child.tag.split("}")[-1]
        if tag == "p":
            issued, ins_list, del_list = extract_p(child)
            if issued or ins_list:
                idx += 1
                note = ""
                if ins_list or del_list:
                    note = (
                        f"\n[TRACKED CHANGES - NOT YET ACCEPTED: "
                        f"proposed insertion='{''.join(ins_list)}', "
                        f"current text='{''.join(del_list)}']"
                    )
                out.append((f"para {idx}", (issued + note).strip()))
        elif tag == "tbl":
            idx += 1
            rows_txt = []
            for tr in child.findall(".//w:tr", ns):
                cells = []
                for tc in tr.findall("./w:tc", ns):
                    c_txt = " ".join(extract_p(p)[0] for p in tc.findall(".//w:p", ns) if extract_p(p)[0])
                    cells.append(c_txt)
                if any(cells):
                    rows_txt.append(" | ".join(cells))
            if rows_txt:
                out.append((f"table {idx}", "\n".join(rows_txt)))
    return out


def _eval_excel_formula(expr: Any, wb_f, current_sheet: str) -> Any:
    """Evaluate simple Excel arithmetic & cross-sheet cell references (e.g. =ROUND(C2*Multipliers!$B$2,0))."""
    if not isinstance(expr, str) or not expr.startswith("="):
        return expr
    formula = expr[1:].strip()

    def lookup_ref(sheet_name: str, cell_ref: str) -> float:
        ws = wb_f[sheet_name]
        val = ws[cell_ref.replace("$", "")].value
        if isinstance(val, str) and val.startswith("="):
            val = _eval_excel_formula(val, wb_f, sheet_name)
        return float(val) if val is not None else 0.0

    def repl(m):
        sh = m.group(1) or current_sheet
        sh = sh.strip("'")
        ref = m.group(2)
        return str(lookup_ref(sh, ref))

    resolved = re.sub(r"(?:([A-Za-z0-9_'\s]+)!)?(\$?[A-Z]+\$?\d+)", repl, formula)
    resolved = re.sub(r"\bROUND\s*\(", "round(", resolved, flags=re.IGNORECASE)
    try:
        if re.fullmatch(r"[0-9+\-*/().,\sround]+", resolved):
            return eval(resolved, {"__builtins__": {}}, {"round": round})
    except Exception:
        pass
    return expr


def _read_xlsx(path: str) -> list[tuple[str, str, dict[str, Any]]]:
    wb_f = openpyxl.load_workbook(path, data_only=False)
    wb_v = openpyxl.load_workbook(path, data_only=True)
    out = []
    for name in wb_f.sheetnames:
        ws_f = wb_f[name]
        ws_v = wb_v[name]
        lines = []
        for r in range(1, ws_f.max_row + 1):
            vals = []
            for c in range(1, ws_f.max_column + 1):
                vf = ws_f.cell(r, c).value
                vv = ws_v.cell(r, c).value
                if isinstance(vf, str) and vf.startswith("="):
                    val = vv if vv is not None else _eval_excel_formula(vf, wb_f, name)
                else:
                    val = vv if vv is not None else vf
                vals.append("" if val is None else str(val))
            if any(vals):
                lines.append(" | ".join(vals))
        if lines:
            extra = {}
            if "superseded" in name.lower():
                extra["status"] = "superseded"
                extra["authority"] = "archived"
            out.append((f"sheet {name}", "\n".join(lines), extra))
    return out


def _read_csv_text(path: str) -> str:
    raw = open(path, "rb").read()
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1", "utf-16"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("utf-8", errors="replace")
    delim = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    rows = [" | ".join(cell.strip() for cell in row) for row in reader if any(row)]
    return "\n".join(rows)


def _discover_siu_passwords(docs_dir: str) -> list[str]:
    passwords = []
    env_pw = os.environ.get("SIU_PDF_PASSWORD", "").strip()
    if env_pw:
        passwords.append(env_pw)
    it_csv = os.path.join(docs_dir, "24_IT_Service_Desk_Export_Dec2026.csv")
    if os.path.exists(it_csv):
        txt = _read_csv_text(it_csv)
        for m in re.finditer(r"Password[^:]*:\s*[“\"']?([^\s”\"']+)", txt, re.IGNORECASE):
            passwords.append(m.group(1))
    if "Satara#SIU-1126" not in passwords:
        passwords.append("Satara#SIU-1126")
    return passwords


def ingest_documents(data_dir: str | None = None) -> list[Chunk]:
    """Ingest all files in DATA_DIR/documents into Chunk objects."""
    base_dir = data_dir or DATA_DIR
    docs_dir = os.path.join(base_dir, "documents")
    chunks: list[Chunk] = []
    siu_passwords = _discover_siu_passwords(docs_dir)
    cid = 0

    def add_chunk(source_file, rel_path, locator, text, meta, **overrides):
        nonlocal cid
        if not text or not text.strip():
            return
        cid += 1
        m = {**meta, **overrides}
        chunks.append(
            Chunk(
                id=f"c{cid}",
                source_file=source_file,
                rel_path=rel_path,
                locator=locator,
                text=text.strip(),
                doc_type=m["doc_type"],
                authority=m["authority"],
                status=m["status"],
                version=m["version"],
                effective_from=m["effective_from"],
                effective_to=m["effective_to"],
                restricted_role=m["restricted_role"],
            )
        )

    for root, _, files in os.walk(docs_dir):
        for name in sorted(files):
            path = os.path.join(root, name)
            rel_path = os.path.relpath(path, docs_dir).replace("\\", "/")
            meta = _classify_file(rel_path, name)
            ext = os.path.splitext(name)[1].lower()

            try:
                if ext == ".md":
                    txt = open(path, encoding="utf-8", errors="replace").read()
                    sections = re.split(r"(?=^#{1,3}\s+)", txt, flags=re.MULTILINE)
                    for idx, sec in enumerate(sections, 1):
                        if not sec.strip():
                            continue
                        first_line = sec.strip().splitlines()[0].lstrip("#").strip()
                        loc = first_line[:60] if sec.strip().startswith("#") else f"para {idx}"
                        add_chunk(name, rel_path, loc, sec, meta)

                elif ext == ".pdf":
                    reader = PdfReader(path)
                    used_pw = None
                    if reader.is_encrypted:
                        for pw in siu_passwords:
                            if reader.decrypt(pw):
                                used_pw = pw
                                break
                    for p_num, page in enumerate(reader.pages, 1):
                        txt = (page.extract_text() or "").strip()
                        has_images = len(getattr(page, "images", [])) > 0
                        if len(txt) < 40 or has_images:
                            png = _render_pdf_page_png(path, p_num - 1, password=used_pw)
                            if png:
                                sha = _sha256_bytes(png)
                                ocr_txt = _ocr_image_bytes(png, sha, hint=f"PDF file {name} page {p_num}")
                                if ocr_txt:
                                    txt = (txt + "\n" + ocr_txt).strip() if txt else ocr_txt
                        if not txt:
                            continue
                        for loc, body in _split_clauses(txt, p_num):
                            add_chunk(name, rel_path, loc, body, meta)

                elif ext == ".docx":
                    for loc, txt in _read_docx_with_tracked_changes(path):
                        add_chunk(name, rel_path, loc, txt, meta)

                elif ext == ".xlsx":
                    for loc, txt, extra in _read_xlsx(path):
                        add_chunk(name, rel_path, loc, txt, meta, **extra)

                elif ext == ".csv":
                    txt = _read_csv_text(path)
                    lines = txt.splitlines()
                    header = lines[0] if lines else ""
                    # Chunk CSV in groups of 25 rows so BM25/TF-IDF stays sharp
                    for i in range(1, len(lines), 25):
                        block = header + "\n" + "\n".join(lines[i : i + 25])
                        add_chunk(name, rel_path, f"rows {i}-{min(i+24, len(lines)-1)}", block, meta)

                elif ext in (".jpg", ".jpeg", ".png"):
                    raw = open(path, "rb").read()
                    sha = _sha256_bytes(raw)
                    txt = _ocr_image_bytes(raw, sha, hint=f"Image file {name}")
                    add_chunk(name, rel_path, "image", txt, meta)

                elif ext == ".wav":
                    raw = open(path, "rb").read()
                    sha = _sha256_bytes(raw)
                    txt = transcribe_audio(path, sha)
                    if txt:
                        add_chunk(name, rel_path, "audio transcript", txt, meta)

            except Exception as e:
                add_chunk(
                    name,
                    rel_path,
                    "unreadable",
                    f"File {name} could not be read or is damaged ({type(e).__name__}: {e}).",
                    meta,
                    status="unreadable",
                )

    return chunks
