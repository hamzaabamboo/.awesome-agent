#!/usr/bin/env python3
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

STYLE = Path(__file__).resolve().parents[1] / "assets" / "engraving.mss"
MSCORE = shutil.which("mscore") or "/Applications/MuseScore 4.app/Contents/MacOS/mscore"


def render_pdfs(files, pdf_dir):
    pdf_dir.mkdir(parents=True, exist_ok=True)
    job = [{"in": str(f), "out": str(pdf_dir / (f.stem + ".pdf"))} for f in files]
    job_path = pdf_dir / "mscore-job.json"
    job_path.write_text(json.dumps(job))
    result = subprocess.run([MSCORE, "-S", str(STYLE), "-j", str(job_path)], capture_output=True, text=True)
    job_path.unlink()
    missing = [j["out"] for j in job if not Path(j["out"]).exists()]
    if missing:
        raise SystemExit(f"MuseScore failed for {missing}\n{result.stderr[-2000:]}")


def page_images(pdf_dir, pages_dir):
    """One grey PNG per page of every PDF, for the curator to read."""
    pages_dir.mkdir(parents=True, exist_ok=True)
    for pdf in sorted(pdf_dir.glob("*.pdf")):
        subprocess.run(["pdftoppm", "-r", "90", "-gray", "-png", str(pdf), str(pages_dir / pdf.stem)], check=True)


def main():
    parser = argparse.ArgumentParser(description="Redraw the PDFs and page images of finished songs from their MusicXML")
    parser.add_argument("finals", type=Path, nargs="+", help="OUT/SONG/final directories")
    args = parser.parse_args()
    for final in args.finals:
        with tempfile.TemporaryDirectory(dir=final) as tmp:
            pdf, pages = Path(tmp) / "pdf", Path(tmp) / "pages"
            render_pdfs(sorted(final.glob("score/**/*.musicxml")), pdf)
            page_images(pdf, pages)
            for fresh in (pdf, pages):
                shutil.rmtree(final / fresh.name, ignore_errors=True)
                shutil.move(str(fresh), final / fresh.name)
        print(final, len(list((final / "pages").glob("*.png"))), "pages")


if __name__ == "__main__":
    main()
