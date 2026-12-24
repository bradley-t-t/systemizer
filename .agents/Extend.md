# Extend It

What a setup can add from its own systems folder. An update to Systemizer leaves all of it in place.

## Shape the page

Files in `systems/page/` add to the page:

| File | Where it goes |
| --- | --- |
| `Head.html` | in the head |
| `Tabs.html` | after the last tab in the bar |
| `Needs.html` | first among the cards at the top of the home page |
| `Beside.html` | beside those cards |
| `Views.html` | as further views, each a `<section class="view" id="view-name" data-view="name">` |
| `Dialogs.html` | after the views |
| `Styles.css`, `Widths.css` | after the page's styles, and after its rules for narrow screens |
| `Scripts.js` | after the page's scripts, inside the same block |

A file with the name of one of the engine's own parts, such as `PageTheme.css` for the colors and the font, takes its place. The parts are in `systemizer/constants/pages/parts/`. To split a large file, name the pieces in it, one to a line: `/*PART Clock.js*/`. A file that nothing names stops the build, so none is left behind unused.

## Add your own counts

Put `ExtensionService.py` in the systems folder. Each function in it is optional:

```python
def counts(systems, at_door):
    """One line for each system with no owner's file."""
    return {"unowned": [s["slug"] for s in systems if not s["files"]]}
```

The count joins the first line of `check`, and of `door` when `at_door` is true. The other functions it may define change how `files` paths are tested and which links count as missing. They are listed at the top of `systemizer/services/registers/SystemExtensionService.py`. The file runs as code on every `check` and `door`, so read one before you copy it.

A box that means the same thing on every chart can have its labels fixed for good:

```json
"labels": {"Failed Jobs": ["Fails", "Repairs"]}
```

Every arrow into a box with that heading must then say "Fails", and the arrow back says "Repairs".
