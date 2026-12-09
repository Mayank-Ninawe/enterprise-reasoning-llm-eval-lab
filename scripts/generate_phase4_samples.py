import csv
from pathlib import Path

import fitz
import openpyxl
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "phase4-samples"
SAMPLE_TEXT = [
    "EXAMPLE MERCHANT",
    "RECEIPT",
    "Transaction Date: 2026-01-03",
    "Currency: USD",
    "Subtotal: 20.00",
    "Tax: 1.60",
    "Total: 21.60",
]


def build_receipt_image(path: Path, *, rotation: int = 0, low_quality: bool = False) -> None:
    image = Image.new("RGB", (1200, 1500), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=56)
    for index, line in enumerate(SAMPLE_TEXT):
        draw.text((80, 80 + index * 160), line, fill="black", font=font)
    if rotation:
        image = image.rotate(rotation, expand=True)
    if low_quality:
        image = image.resize((180, 225)).resize((1200, 1500))
    image.save(path)
    image.close()


def build_pdf(path: Path, *, scanned: bool) -> None:
    document = fitz.open()
    if scanned:
        image_path = OUTPUT / "_receipt.png"
        build_receipt_image(image_path)
        page = document.new_page(width=612, height=792)
        page.insert_image(page.rect, filename=str(image_path))
        image_path.unlink(missing_ok=True)
    else:
        page = document.new_page(width=612, height=792)
        page.insert_text((60, 80), "\n".join(SAMPLE_TEXT), fontsize=16)
    document.save(path)
    document.close()


def main() -> int:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    build_pdf(OUTPUT / "digital-invoice.pdf", scanned=False)
    build_pdf(OUTPUT / "scanned-receipt.pdf", scanned=True)

    hybrid = fitz.open()
    first = hybrid.new_page()
    first.insert_text((60, 80), "Digital page\nInvoice Number: TEST-1001\nCurrency: USD\nTotal: 21.60", fontsize=16)
    image_path = OUTPUT / "_hybrid.png"
    build_receipt_image(image_path)
    second = hybrid.new_page()
    second.insert_image(second.rect, filename=str(image_path))
    hybrid.save(OUTPUT / "hybrid-multipage.pdf")
    hybrid.close()
    image_path.unlink(missing_ok=True)

    build_receipt_image(OUTPUT / "receipt.png")
    build_receipt_image(OUTPUT / "invoice.jpg")
    build_receipt_image(OUTPUT / "rotated-receipt.png", rotation=90)
    build_receipt_image(OUTPUT / "low-quality-receipt.png", low_quality=True)
    Image.new("RGB", (800, 1000), "white").save(OUTPUT / "blank.png")

    with (OUTPUT / "expenses.csv").open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["Date", "Merchant", "Currency", "Total", "Note"])
        writer.writerow(["2026-01-03", "Example Merchant", "USD", "21.60", "Synthetic"])
        writer.writerow(["2026-01-04", "Example Travel", "EUR", "35.00", ""])

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Expenses"
    sheet.append(["Date", "Merchant", "Currency", "Total"])
    sheet.append(["2026-01-03", "Example Merchant", "USD", 21.60])
    sheet.append(["2026-01-04", "Example Travel", "EUR", 35.00])
    workbook.save(OUTPUT / "expenses.xlsx")
    workbook.close()
    print(f"Generated synthetic samples in {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
