#!/usr/bin/env python3
"""booklet.md -> booklet-full.md -> booklet.html -> booklet.pdf (Tufte-ish, via Pandoc + WeasyPrint).

    brew install pandoc pango      # once (macOS)
    pip install -r requirements.txt
    python make_pdf.py
"""
import shutil, subprocess, sys
from pathlib import Path

import build_roadbook as rb


def main():
    if not shutil.which("pandoc"):
        sys.exit("Pandoc not found. Install it with: brew install pandoc")
    try:
        from weasyprint import HTML
    except Exception as e:   # ImportError, or OSError when the Pango library is missing
        sys.exit(f"WeasyPrint cannot load ({e}).\nInstall with: pip install weasyprint  and  brew install pango")

    rb.assemble("booklet.md", "booklet-full.md", Path("build") / "generated")
    subprocess.run(
        ["pandoc", "booklet-full.md",
         "-f", "markdown-implicit_figures",   # keep the QR image a plain <img>, not a captioned figure
         "-t", "html5", "-s", "--css", "tufte.css",
         "-M", "document-css=false",          # drop Pandoc's own page styling
         "-o", "booklet.html"],
        check=True)
    HTML(filename="booklet.html").write_pdf("booklet.pdf")
    print("done: booklet.pdf")


if __name__ == "__main__":
    main()
