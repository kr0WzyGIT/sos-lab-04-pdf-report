import os
from io import BytesIO
from pathlib import Path
from threading import Lock
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from models import CompatibilityResult
from repository import BenchmarkRow, BuildRow, ComponentRow


CATEGORY_NAMES = {
    "cpu": "Процессор", "motherboard": "Материнская плата",
    "ram": "Оперативная память", "gpu": "Видеокарта",
    "storage": "Накопитель", "psu": "Блок питания",
    "case": "Корпус", "cooler": "Кулер",
}
CHECK_RESULTS = {
    "compatible": "Пройдена. По проверенным параметрам конфликтов не найдено.",
    "incompatible": "Обнаружена несовместимость.",
    "undetermined": "Для проверки не хватает характеристик.",
}
PRESET_NAMES = {"low": "Низкие", "medium": "Средние", "high": "Высокие", "ultra": "Ультра"}
INK = colors.HexColor("#183049")
LINE = colors.HexColor("#CCD7E2")

FONT_DIR = Path(os.environ.get("PC_REPORT_FONT_DIR") or Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts")
pdfmetrics.registerFont(TTFont("BuildArial", str(FONT_DIR / "arial.ttf")))
pdfmetrics.registerFont(TTFont("BuildArialBold", str(FONT_DIR / "arialbd.ttf")))
PDF_LOCK = Lock()

BODY = ParagraphStyle("Body", fontName="BuildArial", fontSize=10.5, leading=15, textColor=INK)
TITLE = ParagraphStyle(
    "Title", parent=BODY, fontName="BuildArialBold", fontSize=22, leading=27,
    spaceAfter=12, keepWithNext=True,
)
HEADING = ParagraphStyle(
    "Heading", parent=BODY, fontName="BuildArialBold", fontSize=13, leading=18,
    spaceBefore=17, spaceAfter=6, keepWithNext=True,
)
NAME = ParagraphStyle(
    "BuildName", parent=HEADING, fontSize=15, leading=20, spaceBefore=0,
)
NOTE = ParagraphStyle("Note", parent=BODY, fontSize=9, leading=13, spaceBefore=6)
CELL = ParagraphStyle("Cell", parent=BODY, fontSize=9, leading=12)
CELL_HEADER = ParagraphStyle("CellHeader", parent=CELL, fontName="BuildArialBold")


def pdf_table(labels, rows, widths) -> Table:
    header = [Paragraph(escape(label), CELL_HEADER) for label in labels]
    body = [[Paragraph(escape(str(value)), CELL) for value in row] for row in rows]
    table = Table([header, *body], colWidths=widths, repeatRows=1, splitInRow=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE8F2")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6FA")]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return table


def render_build_pdf(
    build: BuildRow,
    components: tuple[ComponentRow, ...],
    compatibility: CompatibilityResult,
    benchmarks: tuple[BenchmarkRow, ...],
) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=48, rightMargin=48, topMargin=46,
        bottomMargin=46, title="Отчёт о конфигурации ПК",
    )
    width = document.width - 12
    story = [
        Paragraph("Отчёт о конфигурации ПК", TITLE),
        Paragraph(escape(build.name), NAME),
        Paragraph(f"Идентификатор сборки: {escape(build.id)}", BODY),
        Paragraph("Комплектующие", HEADING),
        pdf_table(
            ("Категория", "Модель"),
            ((CATEGORY_NAMES[item.category], item.name) for item in components),
            (width * .34, width * .66),
        ),
        Paragraph("Совместимость", HEADING),
        Paragraph(CHECK_RESULTS[compatibility.status], BODY),
    ]
    for issue in compatibility.issues:
        story.append(Paragraph(escape(issue.message), NOTE))

    story.append(Paragraph("Оценка производительности", HEADING))
    if benchmarks:
        story.append(pdf_table(
            ("Игра", "Разрешение", "Настройки", "Средний FPS", "Мин.–макс."),
            ((row.game, row.resolution, PRESET_NAMES.get(row.preset, row.preset),
              f"{row.average:g}", f"{row.minimum:g}–{row.maximum:g}") for row in benchmarks),
            tuple(width * share for share in (.31, .17, .18, .18, .16)),
        ))
        story.append(Paragraph(
            "FPS — число кадров в секунду. Среднее и диапазон рассчитаны по учебным замерам "
            "для пары процессора и графики при указанных настройках.", NOTE,
        ))
    elif compatibility.status == "compatible":
        story.append(Paragraph("Для выбранных процессора и графики в базе нет замеров.", BODY))
    else:
        story.append(Paragraph("Оценка доступна после успешной проверки совместимости.", BODY))

    # ReportLab использует общие объекты встроенных шрифтов.
    with PDF_LOCK:
        document.build(story)
    return buffer.getvalue()
