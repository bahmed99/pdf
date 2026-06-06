
import pdfplumber
import fitz  # pymupdf
from pathlib import Path


def pdf_to_text(pdf_path: str, output_path: str = None, method: str = "auto") -> str:
    """
    Convertit un PDF en texte en préservant la mise en page.

    Args:
        pdf_path   : Chemin vers le fichier PDF
        output_path: Chemin du fichier texte de sortie (optionnel)
        method     : "layout"  → pymupdf  (meilleur pour colonnes/espacement)
                     "tables"  → pdfplumber (meilleur pour tableaux structurés)
                     "auto"    → détecte et combine les deux

    Returns:
        Le texte extrait sous forme de string
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {pdf_path}")

    if method == "layout":
        result = _extract_with_pymupdf(pdf_path)
    elif method == "tables":
        result = _extract_with_tables(pdf_path)
    else:
        result = _extract_auto(pdf_path)

    if output_path:
        Path(output_path).write_text(result, encoding="utf-8")
        print(f"✅ Fichier sauvegardé : {output_path}")

    return result


# ── Méthode 1 : pymupdf (préserve l'espacement spatial) ────────────────────────

def _extract_with_pymupdf(pdf_path: Path) -> str:
    """Utilise PyMuPDF en mode 'blocks' — préserve colonnes et alignements."""
    doc = fitz.open(str(pdf_path))
    pages_text = []

    for page_num, page in enumerate(doc, start=1):
        header = f"\n{'='*60}\n  PAGE {page_num}\n{'='*60}\n"

        # "blocks" trie les blocs de texte par position verticale
        blocks = page.get_text("blocks", sort=True)
        page_lines = []
        for block in blocks:
            if block[6] == 0:  # type 0 = texte (type 1 = image)
                page_lines.append(block[4].strip())

        pages_text.append(header + "\n\n".join(page_lines))

    doc.close()
    return "\n".join(pages_text)


# ── Méthode 2 : pdfplumber (tableaux structurés en ASCII) ──────────────────────

def _extract_with_tables(pdf_path: Path) -> str:
    """Utilise pdfplumber — détecte et formate les tableaux en ASCII."""
    pages_text = []

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            page_content = [f"\n{'='*60}", f"  PAGE {page_num}", f"{'='*60}\n"]

            tables = page.extract_tables()
            table_bboxes = [t.bbox for t in page.find_tables()] if tables else []

            # Texte hors tableaux
            if table_bboxes:
                text_outside = _extract_text_outside_tables(page, table_bboxes)
            else:
                text_outside = page.extract_text() or ""

            # Reconstruire page : texte + tableaux dans l'ordre vertical
            elements = []
            if text_outside:
                elements.append((0, "text", text_outside))
            for i, table in enumerate(tables):
                y_pos = table_bboxes[i][1] if i < len(table_bboxes) else i * 100
                elements.append((y_pos, "table", table))

            elements.sort(key=lambda x: x[0])

            for _, kind, content in elements:
                if kind == "text":
                    page_content.append(content)
                else:
                    page_content.append(_format_table(content))

            pages_text.append("\n".join(page_content))

    return "\n".join(pages_text)


def _extract_text_outside_tables(page, table_bboxes):
    """Extrait le texte en excluant les zones de tableaux."""
    words = page.extract_words()
    filtered_words = []
    for word in words:
        in_table = any(
            bbox[0] <= word["x0"] and word["x1"] <= bbox[2] and
            bbox[1] <= word["top"] and word["bottom"] <= bbox[3]
            for bbox in table_bboxes
        )
        if not in_table:
            filtered_words.append(word["text"])
    return " ".join(filtered_words)


def _format_table(table: list) -> str:
    """Formate un tableau en ASCII avec colonnes alignées."""
    if not table:
        return ""

    cleaned = [
        [str(cell).strip() if cell is not None else "" for cell in row]
        for row in table
    ]

    col_count = max(len(row) for row in cleaned)
    col_widths = [0] * col_count
    for row in cleaned:
        for i, cell in enumerate(row):
            if i < col_count:
                col_widths[i] = max(col_widths[i], len(cell))

    separator = "+" + "+".join("-" * (w + 2) for w in col_widths) + "+"

    lines = [separator]
    for idx, row in enumerate(cleaned):
        cells = []
        for i in range(col_count):
            cell = row[i] if i < len(row) else ""
            cells.append(f" {cell:<{col_widths[i]}} ")
        lines.append("|" + "|".join(cells) + "|")
        if idx == 0:  # Séparateur après l'en-tête
            lines.append(separator)
    lines.append(separator)

    return "\n".join(lines) + "\n"


# ── Méthode auto : combine les deux ────────────────────────────────────────────

def _extract_auto(pdf_path: Path) -> str:
    """
    Détecte si le PDF contient des tableaux :
    - Oui → pdfplumber pour les tableaux
    - Non → pymupdf seul (plus fidèle à la mise en page spatiale)
    """
    has_tables = False
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages[:5]:
            if page.extract_tables():
                has_tables = True
                break

    if has_tables:
        print("📊 Tableaux détectés → extraction structurée (pdfplumber)")
        return _extract_with_tables(pdf_path)
    else:
        print("📄 Pas de tableaux → extraction layout (pymupdf)")
        return _extract_with_pymupdf(pdf_path)


# ── Utilisation ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    text = pdf_to_text(
        pdf_path="mon_fichier.pdf",
        output_path="sortie.txt",  # Optionnel
        method="auto"              # "auto" | "layout" | "tables"
    )
    print(text[:1000])
