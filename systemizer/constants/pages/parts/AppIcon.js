// The picture beside the name in the bar, of the browser tab, and of the app when the page is installed as one from the Claude desktop app.
const iconUrl = /*ICON*/;

/* The picture as a square PNG data link. The desktop app takes none of 256 KB or more, so a detailed one is drawn smaller. */
function iconPng(image) {
  for (const side of [512, 256, 128]) {
    const canvas = document.createElement('canvas'), pen = canvas.getContext('2d');
    canvas.width = canvas.height = side;
    const fit = side / Math.max(image.naturalWidth, image.naturalHeight), wide = image.naturalWidth * fit, high = image.naturalHeight * fit;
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
