# margot.life

```bash
node site/make.mjs                      # builds site/live/, the real page of Margot on a made-up workspace
python3 -m http.server 4795 -d site     # http://localhost:4795
node site/make.mjs pictures             # takes the pictures of img/ again, after a change they show
```

The site is the folder itself, once `live/` is built: static files, with nothing to install. `.github/workflows/site.yml` publishes it on GitHub Pages at each push to `main` that changes what it shows. `pictures` drives a Chromium browser with Playwright, named by `PLAYWRIGHT` and `BROWSER` as for `docs/screenshots/take.mjs`, and needs `cwebp`.

- `scene.js` is the anamorphosis: a picture is cut into hexagons, three by three as in the logo, and each fragment goes away along the ray that an eye sends through it, growing as it goes. That eye alone sees the picture whole. How far the camera is from it opens the gaps, draws the corners and turns the lamp on. A fragment is a matt card whose edge is painted where its picture has colour: nothing glows.
- `page.js` is the page without its scene: the stops of the walk, the bar, and Margot's own page inside the frames. Its links scroll without writing a `#` in the address.
- `walk.js` is the walk. Every chapter stands in the window, and scrolling moves the eye: a stop holds while it is read, the camera on the eye of its picture, then the walk goes on to the next. `WAYS` gives each passage a way of its own, after what it leads to: rails for the releases, a clock's hand for the CI, a tunnel for the phone. What moves goes through `glide`, so that it starts as gently as it stops: nothing follows the scroll directly.
- The scene draws every motion of a picture, the view that comes near each thing that is said included. The page itself fades in over it once nothing moves, for a visitor who stays.
- The four tasks of the second chapter are cards of the board in the fourth: they leave their sentence, wait on a fragment, and land where the picture has them. One that the picture draws much wider has no `data-land`, and fades on its way.
- `live/` is `index.html`, `stand-in.js` and the workspace of `docs/screenshots/acme.mjs`. `stand-in.js` answers in the browser what `margot.py` answers on a computer, and its agents are made up. `make.mjs` stops when an edit of `index.html` moves a line it replaces.
- In `index.html`, `data-on` is what a picture highlights, `data-near` what the view comes near and `data-land` where a card lands: left, top, width and height, in percent of the picture. Those that end in `-small` are for phones. Check them after `pictures`.
- Without WebGL, with `prefers-reduced-motion`, or on a window less than 480 px tall, the chapters follow one another with stills of the scene, and `vendor/three.js` is never asked for. A computer too slow for the scene ends there as well, once fewer pixels were not enough.
- Every sentence of the page is one that Margot's README holds true: change both together.
