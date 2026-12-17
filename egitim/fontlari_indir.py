"""Eğitim için el yazısı fontlarını npm'den (@fontsource, OFL/Apache lisanslı) indir ve TTF'ye çevir.
Gerekli: node/npm ve fonttools.

    python -m egitim.fontlari_indir egitim/fontlar
"""
import glob
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from fontTools.ttLib import TTFont

FONTLAR = """patrick-hand indie-flower shadows-into-light gloria-hallelujah architects-daughter reenie-beanie
homemade-apple rock-salt permanent-marker just-another-hand covered-by-your-grace sue-ellen-francisco
nothing-you-could-do zeyada over-the-rainbow annie-use-your-telescope gochi-hand schoolbell coming-soon handlee
short-stack delius dancing-script satisfy nanum-pen-script mynerve kristi la-belle-aurore waiting-for-the-sunrise
just-me-again-down-here swanky-and-moo-moo the-girl-next-door shantell-sans itim sriracha mali neucha kalam
caveat""".split()


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "egitim/fontlar")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for ad in FONTLAR:
            r = subprocess.run(["npm", "pack", f"@fontsource/{ad}"], cwd=tmp, capture_output=True, text=True,
                               shell=sys.platform == "win32")
            tgz = r.stdout.strip().splitlines()[-1] if r.returncode == 0 else None
            if not tgz:
                print("indirilemedi:", ad)
                continue
            hedef = Path(tmp) / ad
            with tarfile.open(Path(tmp) / tgz) as t:
                t.extractall(hedef, filter="data")
            for sub in ("latin", "latin-ext"):
                aday = sorted(glob.glob(str(hedef / "package" / "files" / f"*-{sub}-400-normal.woff")))
                if aday:
                    f = TTFont(aday[0])
                    f.flavor = None
                    (out / ad).mkdir(exist_ok=True)
                    f.save(out / ad / f"{sub}.ttf")
            print("tamam:", re.sub(r"-", " ", ad))


if __name__ == "__main__":
    main()
