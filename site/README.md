# margot.life

```bash
node site/make.mjs                      # builds site/live/, the real page of Margot on a made-up workspace
python3 -m http.server 4795 -d site     # http://localhost:4795
node site/make.mjs pictures             # takes the pictures of img/ again, after a change they show
```

The site is the folder itself, once `live/` is built: static files, with nothing to install. `.github/workflows/site.yml` publishes it on GitHub Pages at each push to `main` that changes what it shows. `pictures` drives a Chromium browser with Playwright, named by `PLAYWRIGHT` and `BROWSER` as for `docs/screenshots/take.mjs`, and needs `cwebp`.

- `scene.js` is the anamorphosis: a picture is cut into hexagons, three by three as in the logo, and each fragment goes away along the ray that an eye sends through it, growing as it goes. That eye alone sees the picture whole. Everything else follows from how far the camera is from it: the light, the gaps, the corners.
- `page.js` walks. A chapter holds while it is read, the camera on the eye of its picture, then scrolling flies to the next. Once a picture has lined up, its image covers the scene, then the page itself covers the image, and nothing is drawn behind them.
- `live/` is `index.html`, `stand-in.js` and the workspace of `docs/screenshots/acme.mjs`. `stand-in.js` answers in the browser what `margot.py` answers on a computer, and its agents are made up. `make.mjs` stops when an edit of `index.html` moves a line it replaces.
- The highlights of a picture, `data-on` in `index.html`, are its left, top, width and height in percent: check them after `pictures`.
- Without WebGL, with `prefers-reduced-motion`, or on a window less than 480 px tall, the chapters follow one another with stills of the scene, and `vendor/three.js` is never asked for. A computer too slow for the scene ends there as well, once fewer pixels were not enough.
- Every sentence of the page is one that Margot's README holds true: change both together.
