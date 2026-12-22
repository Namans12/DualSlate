# DualSlate website

Plain HTML, CSS and JavaScript. There is no build step and nothing to install.

| File | What it is |
|---|---|
| `index.html` | All the text and links |
| `style.css` | Colours, layout and motion |
| `app.js` | The two-screen demo, scroll motion, setup tabs and download links |
| `img/` | The rendered pictures: the devices in three sizes, the cable, and two close-ups in two sizes |
| `render/` | The 3D scene those pictures come from. It isn't deployed |
| `fonts/` | Geist and its licence |
| `grain.png`, `pen.svg` | Background grain and drawing cursor |
| `vercel.json` | Security and cache headers |
| `og.jpg` | Preview image shown when the link is shared |

## Deploy on Vercel

1. On vercel.com, choose **Add New > Project** and import `Namans12/DualSlate`.
2. Set **Root Directory** to `website` and leave everything else as it is.
3. Press **Deploy**. Later pushes to `main` deploy by themselves.

## What each visitor sees

`app.js` works out the visitor's system. The main button then says Download for Windows, Mac or Android and
downloads that package, the matching column and download card are highlighted, the setup steps open on the right
tab, and the demo laptop gets Windows or Mac window buttons. On anything else, such as an iPhone, the button goes
to the download section and nothing is highlighted.

## New releases

Nothing to do. On each visit the page asks GitHub for the newest `.exe`, `.dmg` and `.apk` and updates
the buttons, versions and sizes. The links written in `index.html` are the fallback when GitHub can't be
reached, so refresh those now and then.

A Mac package whose name starts with `DualSlate` also hides the note about the old "Extended Display" name.

## Changing the pictures

Edit `render/scene.py` and run `render/render.sh`. The laptop, tablet, cable and pen are modelled there in
centimetres, and the page uses the same centimetres for everything it draws on the two screens. If you move
or resize a screen, also update the `screens` outline in `index.html`, `ZONES` in `app.js`, and `.dock` and
`.idle` in `style.css`.

## Run it locally

```bash
python3 -m http.server 4173 --directory website
```
