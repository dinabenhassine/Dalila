"""OCR des cahiers des charges de lotissement (PDF scannés) avec l'OCR intégré à Windows (fr-FR).

Usage :
    python scripts/ocr_cahiers.py <dossier_des_pdf> [data/cahiers]

Produit un fichier JSON par zone : {"zone_id", "fichier", "pages": [texte page 1, ...]}.
Le code de zone est le préfixe du nom de fichier (ex. 932112__cc-korba-2017.pdf -> 932112).
Reprise possible : un PDF déjà traité est sauté.
Dépendances : requirements-ocr.txt (Windows uniquement).
"""
import asyncio
import json
import sys
import time
from pathlib import Path

import pymupdf
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import BitmapDecoder
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

DPI = 200


async def ocr_png(engine: OcrEngine, png: bytes) -> str:
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(png)
    await writer.store_async()
    writer.detach_stream()
    stream.seek(0)
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    result = await engine.recognize_async(bitmap)
    return "\n".join(line.text for line in result.lines)


async def main(src: Path, dst: Path) -> None:
    engine = OcrEngine.try_create_from_language(Language("fr-FR"))
    if engine is None:
        sys.exit("OCR fr-FR indisponible : installer le pack de langue français de Windows.")
    dst.mkdir(parents=True, exist_ok=True)
    for pdf in sorted(src.glob("*.pdf")):
        zone_id = pdf.name.split("__")[0]
        out = dst / f"{zone_id}.json"
        if out.exists():
            continue
        t0 = time.time()
        doc = pymupdf.open(pdf)
        pages = []
        for page in doc:
            png = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY).tobytes("png")
            pages.append(await ocr_png(engine, png))
        out.write_text(
            json.dumps({"zone_id": zone_id, "fichier": pdf.name, "pages": pages}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        print(f"{pdf.name}: {len(pages)} pages, {sum(map(len, pages))} car., {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    asyncio.run(main(Path(sys.argv[1]), Path(sys.argv[2] if len(sys.argv) > 2 else "data/cahiers")))
