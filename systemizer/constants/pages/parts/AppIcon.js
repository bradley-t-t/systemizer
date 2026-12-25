// The picture beside the name in the bar, of the browser tab, and of the app when the page is installed as one from the Claude desktop app.
const iconUrl = /*ICON*/;
// Systemizer's logo is the mark alone, so it sits on a light page and a dark one. An app's icon needs a tile, so it gets one in
// the page's own color. A setup's own picture is used as it is.
const iconTiled = /*ICON TILE*/;

/* The picture as a square PNG data link. The desktop app takes none of 256 KB or more, so a detailed one is drawn smaller. */
function iconPng(image) {
  for (const side of [512, 256, 128]) {
    const canvas = document.createElement('canvas'), pen = canvas.getContext('2d');
    canvas.width = canvas.height = side;
    if (iconTiled) {
      pen.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--surface');
      pen.beginPath(); pen.roundRect(side * 0.1, side * 0.1, side * 0.8, side * 0.8, side * 0.18); pen.fill();
    }
    const fit = (iconTiled ? 0.58 : 1) * side / Math.max(image.naturalWidth, image.naturalHeight), wide = image.naturalWidth * fit, high = image.naturalHeight * fit;
    pen.drawImage(image, (side - wide) / 2, (side - high) / 2, wide, high);
    const url = canvas.toDataURL('image/png');
    if (url.length < 256000) return url;
  }
  return null;
}

(async () => {
  const link = document.createElement('link');
  link.rel = 'icon'; link.href = iconUrl;
  document.head.append(link);
  $('brand').src = iconUrl; $('brand').hidden = false;
  try {
    const dock = (await reach('desktop'))?.app?.dock;
    if (!dock) return;
    const image = new Image();
    image.src = iconUrl;
    await image.decode();
    const png = iconPng(image);
    if (png) await dock.setIcon(png);
  } catch (e) { /* The app keeps the icon it has. */ }
})();
