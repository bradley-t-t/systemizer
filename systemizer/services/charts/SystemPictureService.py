"""Turns a stored chart into a PNG with whichever Chrome, Chromium or Edge the machine has."""
import datetime
import hashlib
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

from systemizer.services.charts import SystemColorService as colors

BROWSERS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "microsoft-edge", "microsoft-edge-stable",
)
# Space around the chart, in the chart's own background color.
MARGIN = 24
RENDER_SECONDS = 60


def browser():
    found = next((path for path in map(shutil.which, BROWSERS) if path), None)
    return found or sys.exit("No Chrome, Chromium or Edge is installed here, so the chart cannot be made a PNG.")


def picture(svg, name, dark=True):
    """The path of a PNG of this chart at twice its size, in the theme asked for."""
    width, height = (round(float(size)) for size in re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups())
    ground = re.search(r"--label:\s*(#\w+)", colors.css(dark=dark)).group(1)
    page = (f'<!doctype html><meta charset="utf-8"><html data-mode="{"dark" if dark else "light"}"><style>html,body{{margin:0;background:{ground}}}'
            f"body{{padding:{MARGIN}px;width:{width}px}}svg{{display:block}}</style><body>{svg}</body></html>")
    # Two registers may share a chart's name, so the file name carries what the picture shows.
    shown = hashlib.sha256(page.encode()).hexdigest()[:12]
    # A folder for each day, so old pictures go by the folder and none is deleted while another command writes it.
    today, folder = datetime.date.today(), pathlib.Path(tempfile.gettempdir()) / "system-charts"
    for day in folder.glob("????-??-??"):
        if day.name < str(today - datetime.timedelta(days=1)):
            shutil.rmtree(day, ignore_errors=True)
    target = folder / str(today) / f"{name}-{shown}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    work = tempfile.mkdtemp(prefix="system-chart-")
    try:
        source = pathlib.Path(work) / "chart.html"
        source.write_text(page, encoding="utf-8")
        shot = pathlib.Path(work) / "chart.png"
        try:
            subprocess.run([browser(), "--headless", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                            f"--user-data-dir={work}/profile", "--force-device-scale-factor=2",
                            f"--window-size={width + 2 * MARGIN},{height + 2 * MARGIN}",
                            f"--screenshot={shot}", source.as_uri()],
                           capture_output=True, timeout=RENDER_SECONDS)
        except subprocess.TimeoutExpired:
            pass
        if not shot.exists():
            sys.exit(f"The browser made no picture of {name}.")
        shutil.move(shot, target)
    finally:
        # The browser can still hold a file in its profile for a moment, which must not fail the picture.
        shutil.rmtree(work, ignore_errors=True)
    return target
