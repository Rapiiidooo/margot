---
name: margot
description: Change Margot itself, its page, its server or its setup, and check the change without touching the workspaces of whoever runs it. Use it for any work in Margot's own folder.
---

# Working on Margot

`README.md` explains the app, its files and its words.

- Never test on the workspaces of the person who runs Margot. Start a second one on another port, with a register and a workspace of its own:

  ```bash
  export MARGOT_REGISTER="$(mktemp -d)/register.json"
  python3 register.py new Test "$(dirname "$MARGOT_REGISTER")/workspace"
  python3 margot.py 4791
  ```

- That server has a key of its own, in `key.json` beside its register. `python3 key.py code http://localhost:4791` prints a code, and a browser enters at `http://localhost:4791/_key?code=<code>`; a script sends the key as `X-Margot-Key`, with the cookie that this address answers.
- The server reads `index.html` once, at its start: restart the test one after an edit. Once the change holds, `margot restart` shows it in the real one, whose open pages reload by themselves.
- Agents outlive a restart and a test: compare `claude agents --json` before and after, and stop only the ones the test started.
- To test an agent, use a folder Claude Code already trusts: it refuses any other (`terminal.Untrusted`), and a trust prompt is never yours to answer.
- To test what starts, stops or closes one, or finds what it said, start none: give the server a `HOME` of its own and, ahead in its `PATH`, a `claude` that answers `auth status --json`, `agents --json`, `--bg`, `attach`, `stop` and `rm`, and notes what it was asked. Give it an `open` too, which Media's folder calls: a window would come over the owner's work. An agent is live by its file in `~/.claude/sessions`, with the `pid` of a process that runs, and its conversation is a file of `~/.claude/projects`.
- Check the page in a browser, in a window of 1440 px and in one of 2560 px, where CI, Releases or Media sits beside Tasks, and with an agent's panel dragged to its widest, which leaves the page 340 px. A card that Playwright drags needs a few more moves over its new place before it is let go: the browser refuses a drop there until its page has answered a `dragover`. For the dictation, Chromium plays a file as its microphone with `--use-fake-device-for-media-stream --use-file-for-fake-audio-capture=<wav>%noloop`.
- Copying from an agent is checked with one of another computer, as Claude Code writes to a Mac's clipboard by itself, which hides a page that does not: select with the mouse, then paste back in a headless browser, whose clipboard is its own. Playwright's `page.evaluate` counts as a press of the owner, so a refusal shows only once five seconds have gone by without one.
- What the page reads of an agent's prompt goes through `frame`: check it in 13 rows, which a phone's keyboard leaves, with a message of 300 characters sent through the form, and with one that the up arrow brings back, as a prompt taller than its frame hides its start.
- Check it as a phone shows it too, 390 px wide with a touch screen, in Chromium and in WebKit. Safari spends the first tap on what `:hover` reveals, so a control stays in sight under `(hover: none)`; `(pointer: coarse)` brings the message and the keys under an agent. Neither plays a long press or a real scroll: what a finger may select, copy, paste or scroll shows on a simulated iPhone alone. There, a field that takes the keyboard while its menu fades in leaves every list of the page deaf to the finger, more than one time in two: open such a menu without a transition.
- `margot phone` has Tailscale pass the page on: a request with `X-Forwarded-Host` counts only with the host and the `Tailscale-User-Login` of `phone.json`, beside the register. Try both with `curl` on the test server, never with `margot phone`, which changes the real one.
- What a relay brings has two locks, `door.py`, which a passkey opens, then the key: `Door.admit` answers whoever has not passed the first, `Relayed` serves the others. Neither may ever give what opens the other, and a new address of the page is for those who have both.
- The page may show a workspace of another computer, whose Margot `pass_on` asks in its place: a new reading goes in `READINGS`, an answer that is no JSON needs its address in `others.STREAMS`, or its type in `others.PICTURES` for a file of Media, and neither an address nor a script ever comes from what the other one says. Try it with two servers, each with a register of its own, the second taken by `python3 others.py add <address with its code>` with the first one's register.
- An update may go back to the version before: what a new version writes in the owner's files, the previous one must still read.
- Lay the page out by the width the panel leaves it, with `@container board` or the container of `#tasks`, `#themes`, `#ci` or `#media`, never by the window's: a panel dragged wide would push the page's content under it.
- The README's screenshots show the made-up workspace of `docs/screenshots/acme.mjs`: run `docs/screenshots/take.mjs` again after a change they show.
- The site, `site/`, runs `index.html` in the visitor's browser on that same workspace. After an edit of what the page asks its server, answer it in `site/stand-in.js` too, and run `node site/make.mjs`, which stops when the page has moved under it.
- Grep `index.html` for a class before naming one, as its styles reach the whole page.
- The page runs its own scripts alone, and loads nothing from elsewhere (`POLICY`, in `margot.py`): set a handler from its script, never in an attribute, give a new kind of resource its place there, and look for a refusal in the console of both browsers.
- A `workspace.json` may be someone else's: check what comes from it before it reaches a command or an address of the page.
- Confirm what the page cannot undo with its `ask()` dialog.
- Nothing of the person who runs Margot goes into a tracked file: no name, path, workspace or task. `workspaces/` and `~/.config/margot/` stay out of Git.
