<img src="logo.svg" width="72" alt="">

# Margot

The colleague who knows where everything stands: one local page per workspace, with its releases, its tasks and the agents that work on them.

![The tasks of a workspace, with the agent that works on one of them](docs/screenshots/agent.png)

```bash
margot                       # opens http://localhost:4790, and starts it when it isn't running: the first time, with a workspace, Home
margot new "Work"            # makes a workspace in workspaces/, or in the folder given after the name
margot add <folder>          # takes a folder that has a workspace.json
margot add <address>         # shows another computer's workspaces in this page too, and margot remove <name> takes them out
margot show <file> "Title"   # puts an image or a video in the page's Media tab, for an agent that has one to show
margot update                # brings the latest version and restarts on it, the agents going on
margot restart               # after an edit of Margot or of a workspace.json: the open pages reload by themselves
margot stop                  # stops it, the agents going on, and margot start starts it again
margot key                   # prints a code for ten minutes, which a browser new to the page asks for
margot key new               # shuts out every browser and every phone, a lost one first: each asks for a code again
margot phone [name] [colour] # puts the page on your phone, through Tailscale, and margot phone off takes it back
margot phone relay ...       # the same by a relay, without Tailscale
margot phones                # lists who came in by the relay, and margot phones remove <name> turns one away
```

`margot.py` serves the pages on this computer alone, `key.py` keeps the key that opens them, `phone.py` takes them to the owner's phone, by the code that `qr.py` draws, `link.py` has a relay do it, behind the door that `door.py` keeps and by a certificate that `acme.py` asks for, `others.py` shows the workspaces of another computer, `updates.py` looks for a newer Margot, `workspace.py` holds the tasks and the agents of one, `talk.py` finds what was said to them, `setup.py` knows what the agents need on this computer, `catalog.py` the local models worth one and `limits.py` what is left of the week on each plan, `repository.py` reads Git, GitHub and the trackers, `dictation.py` turns the microphone's sound into words, `media.py` keeps the images and the videos that agents show, and `index.html` is the page. The list of workspaces is `~/.config/margot/workspaces.json`, and an empty one gets Home, in `workspaces/`. Python 3.11 or later, nothing to install: `vendor/` holds xterm.js.

## Install

1. Paste one line in a terminal, on a Mac, a Linux computer or a server, with Python 3.11 or later and Git:

   ```bash
   curl -fsSL https://margot.life/install.sh | bash
   ```

2. Margot opens. On a computer, in your browser. On a server, it draws a code, which you scan with your phone: the phone comes in by a private network, [Tailscale](https://tailscale.com), which that line sets up with you.
3. Sign in to your agents: the setup has one button for each, on the computer or on the phone. Then write your first task.

Margot lives in `~/margot`, or in `$MARGOT_HOME`. By hand, clone this repository and link its `margot` into a folder of your `PATH`, as `site/install.sh` does.

Its agents run in Claude Code, Codex or Antigravity, which the setup installs and signs in to; Codex and Antigravity also need tmux. The CI and Releases tabs read GitHub through `gh`, signed in. Ollama, for local models, is optional.

An **Update** button in the header offers a new version, for this computer and for the others of the page: one click brings it and restarts Margot, as `margot update` does in a terminal, while the agents go on. A version that does not start gives way to the previous one, and `update.log`, in Margot's folder, keeps why. To know of it, Margot asks the branch it was cloned from every half hour, while a page shows. A copy with changes of its own is never offered one.

## A workspace

A folder with a `workspace.json`. Only `name` is required. The last line of the workspaces menu makes one in `workspaces/`, as `margot new` does, and opens it: Margot's own agent can then set its logo and projects. The pencil beside a workspace gives it another name, in its `workspace.json`: its `id` stays, and its address with it.

- `root`: the folder its agents start in, from this one, `.` by default. Claude Code starts no agent in a folder whose trust prompt was never accepted: the panel then offers to open Claude Code there, on the provider of the agent's model when it has one, and starts the agent once the owner accepts. Margot's own agent does without the workspace's folder when only that one is not trusted, and asks before each edit of its `workspace.json`.
- `projects`: each has an `id`, a `name`, an `icon` (the names are in `ICONS`, in `index.html`), a `color` or a `theme`, and a `folder` from the root.
- `agents`: roles that are no project, ahead of the projects in the line that starts tasks, in the same form.
- `take_role`: the words that give an agent its project, with `{id}`. Without it, the agent is told to read its folder's AGENTS.md. `role` says it for one project.
- `language`: the one its agents answer in. `mark`: its logo, as a `viewBox` and a `path`, or an `icon` and a `color` of the same names as a project's.

A project with a `base` branch is a repository: it takes a line in Releases, under its `theme`, and its trackers feed the board. `live` is the branch or `live_tag` the tag that its users have, `deploy` the workflow that releases it, `version` the file that names its version or `run_version` a form with `{number}`, `staging` the site that `base` deploys, `prose` a repository whose Markdown is the product, and `to_release` the words for what waits after `base`. A workflow run under way on GitHub hangs under the stop it works for: Live for `live`, Staging or To release for `base`, To merge for any other branch. It shows its time so far against the median of the last five successes of its workflow, the line unfolded links to it, and a click on it opens CI. A workspace without a repository has Tasks and Media alone. A page wide enough, the agent's panel left out, shows Tasks beside CI, Releases or Media, whichever tab was chosen last, or beside Media in a workspace without a repository, once it holds something: the bar between them sets the width of the left one, kept for each workspace as a share of the board, and a double click gives back the automatic one.

![Releases: each repository from the work in progress to what its users have](docs/screenshots/releases.png)

![Releases and Tasks side by side in a wide window](docs/screenshots/wide.png)

## CI

The CI tab, before Releases, follows the GitHub Actions of every repository of the workspace while they run, and counts on its tab the runs under way, its light green while one runs and amber when one waits for an approval.

- Under way: each run with its jobs, as GitHub lists them once queued. A running job names its step and fills its ring toward the median of that job in the last three successes of its workflow, on the run's branch when it has some; the jobs those successes ran that this run has not reached follow, faded, with their usual time. The run itself is timed against the median of the last five successes of its workflow. A queued job says why it waits: its runners busy or offline, no runner with its labels, or GitHub's own runners.
- Runners: each repository's self-hosted runners, with the job each one runs and the jobs that wait for them, then GitHub's runners while a job uses them. GitHub lists a repository's runners only to its admins.
- Finished: the last 15 runs over, a failure with its job and its step, a pull request's run that waits for the owner's approval in amber.

The tab asks Margot every five seconds while it shows. Margot asks GitHub every ten seconds for the runs and the jobs under way, every 30 for the runners and every hour for the workflows' names, each time with the tag of the last answer, which GitHub does not count when nothing changed. The jobs of a run over are asked once.

![CI: the runs under way with their jobs, the runners, and the last runs over](docs/screenshots/ci.png)

## Tasks

A task comes from four places, and starts in the column its source gives it until the owner moves it. Its key is its project and its title, so a title reworded in its file loses its place, unlike one the page renames.

- `tasks.json`: the ones written by hand, with the plus of a column, or started from the button of a project.
- `notes.json`: `you`, what waits for the owner, and `stores`, what an app store holds.
- `tasks/todo*.md` and `docs/milestones.md` of each repository, never copied: `repository.backlog` reads them, except `tasks/todo-prod-deploy.md`, the checks that follow a release.

The cards of a column stand one under the other, whatever the room beside them. Those that would pass its end go on beside them, in as many columns as its width holds at 260 px each, and only then does it scroll.

The cards of a column that share a subject, the start of a title up to its first comma, colon or parenthesis, make one pile, with their projects, their number and the work left on them all. A click lays it out, and it moves whole. Naming tasks `Subject: detail` is all it takes to group them, with the pencil too: a subject typed ahead of a tracker's title stays in `subjects.json`, by the card's key, and its entry is left as it is. A card with an agent of its own stands apart, as its state must show.

The button beside their number starts one agent on the whole pile, which goes to In progress and shows its state; a click on the pile then opens the agent. A task closed or moved out leaves it to the others, and it ends with the last one. The check in its panel closes them all, one agent clearing their trackers.

The search, in the header or with ⌘K (Ctrl+K off the Mac), looks through every workspace at once, for words in any order and without their accents:

- the tasks, by their title, their project, their column and what their tracker says of them,
- the conversations, by their name and by what the owner and the agent said in them, the last time first,
- what the agents showed, the releases with their branches and their last commits, the runs of the CI, and the workspaces.

Each opens where it is: an agent in its panel, stopped or not, a task without one on the board, out of its pile and of a folded column, with the button that opens its agent, an image or a video over the window, a project or a run in its view. `talk.py` reads the conversations from the files where Claude Code and Codex keep them, those of the agents of the board alone, and holds them in memory; Antigravity's are found by their name.

`kanban.json` keeps the columns. The dots of a column rename it, make one after it, or remove it, its cards going back to the column their source gives them, except To do and In progress; a column of the page's own comes back when one is made under its name. They also sort its cards by subject, once: those of one subject come together, then the subjects of one project, or those that several share, each at the place of its first card. The arrow beside the plus of In progress puts its cards by activity, once: those whose agent waits for the owner, those at work, those that finished last, then those whose agent is off. A card with an agent sits in In progress: moved out, it loses its conversation, so that the next agent on it starts blank, which the page says once. `estimates.json` keeps the work left on a card, by its key. The check of a card closes its task, once a question is answered. A line of `tasks.json` or `notes.json` goes at once. For a repository, a new agent, at medium effort, then removes the entry from the trackers and commits them by path. It leaves an entry that still holds open work, and the card says Not closed. Once the card is gone, Margot stops that agent and the task's own, if idle. The pencil of a card, or the one beside the panel's title once it is hovered, renames its task, which keeps its column, its estimate and its agent: a line of `tasks.json` or `notes.json` at once, and for a repository an agent, at medium effort, that rewords the entry and commits the trackers by path. The card shows the new title meanwhile, and says Not renamed if the agent leaves the entry as it was; `renaming.json` keeps each rename until Margot has followed it. On a line of `tasks.json` or `notes.json`, the pencil also offers the projects: the task goes to the one chosen, and its agent keeps the role it started with until it is started over. An entry of a tracker stays in its repository.

![The board of tasks, with their estimates and their agents](docs/screenshots/tasks.png)

## Media

```bash
margot show <file> "Title"   # run by an agent, or from a folder of the workspace
```

The Media tab holds what the agents show, screenshots most often, so that none of them opens a window over the owner's work. Each conversation has its section, under the title of its card, its last file first, and the tab counts those this browser has not shown yet. A click shows one over the whole window, where the arrows go to the others: a second click gives a large image its own size, and a video plays with its controls. With ⌘ or Ctrl, it opens in a tab of the browser. On the computer that runs Margot, the folder button over it, or beside the bin of a conversation, shows it in the Finder as a copy under its title, to move, rename or edit: the tab keeps its own. In an agent's panel, the picture with a number opens what this conversation alone shows, its last file first.

Margot keeps a copy of each in `media/`, beside the list of workspaces, where only the owner reads it: a PNG, a JPEG, a WebP or a GIF of 50 MB at most, an MP4, a MOV or a WebM of 500 MB at most. It holds the last 200 of a workspace, up to 3 GB, for 30 days, unless the bin of a conversation removes its own before. What the owner left in the folder that the Finder shows goes with it, except what they edited. An agent does it once its instructions say so, as the AGENTS.md of a new workspace does.

![The images two agents show](docs/screenshots/media.png)

## Setup

The setup shows what the agents need on this computer. It opens by itself on a browser's first visit, except a phone's, and while no model can open an agent; a model of the menu whose tool is not set up opens it, greyed out, and the plus at the end of the menu opens it at its providers, the card of a new one folded until its button is pressed.

- Tools: Claude Code, Codex and Antigravity, installed or not, and signed in or not as `claude auth status`, `codex login status` and `agy login --status` say, read again each minute, and every few seconds while the setup shows. Install runs the tool's official installer, after a question, and Sign in its own sign-in, in a terminal under the lists; an installer or a download runs to its end even once the page has gone. Codex and Antigravity also need tmux, which Homebrew installs.
- Local models: Ollama, at `OLLAMA_HOST` or 127.0.0.1:11434. Its models that call tools join the menu as `ollama/<name>`, and Install on a model installs Ollama first when it is missing, or opens it when it does not answer. The setup offers the three best scored models that this computer holds beside 8 GB for the rest: a Mac's GPU takes three quarters of its memory unless `iogpu.wired_limit_mb` says otherwise, and an NVIDIA card its own. `catalog.py` finds them: from each of its `FAMILIES` on Hugging Face, it follows the `new_version` links to the newest version that Ollama's library holds, the newest with a score when one has it, reads the memory it takes with an agent's context of 64k tokens from the head of its GGUF file (weights, vision and context, plus 1 GB of buffers), and takes its score, SWE-bench Verified as its makers report it, from its page. Folded under them, uncensored versions of such models, which huihui_ai publishes in Ollama's registry with their refusals taken out, show the score of the model each comes from. It looks again each day, in the background, and keeps what it found in Margot's cache folder. An agent needs that context, which Ollama's settings set. Ollama is an app, not a container: it loads a model at an agent's first message and lets it go five minutes after the last one, unless its settings say otherwise. A model in memory comes first in the line of agents, with the memory Ollama says it takes and a Stop, which the setup has too: after a question, it frees that memory at once, and stops the agents at work on the model, in any workspace, as their next step would load it again, their conversations kept. A model out of memory has a play in the menu of models, and Play in the setup: it loads the model at once, so that its agent's first message does not wait for it, and Ollama lets it go as it would after an answer.
- Images: Ollama makes them on macOS alone for now, so there the setup offers its image models that fit, from `IMAGES` in `catalog.py`, with those it holds. `ollama run x/z-image-turbo "a prompt"` saves an image in the folder it runs in.
- Providers: a service that speaks Anthropic's Messages API, with its address, its key and its models, which join the menu as `<provider>/<model>`, its id kept from its first name, so that a new name leaves the workspaces on the model they chose. `providers.json`, beside the list of workspaces, keeps them, and only the owner reads it.

A model of Ollama or of a provider runs in Claude Code, without an effort. The settings of its session, a file of `~/.config/margot/claude/` that only the owner reads, point it at the provider with `ANTHROPIC_BASE_URL` and `ANTHROPIC_AUTH_TOKEN`, and name that model for each of Claude Code's roles. For a local model, they also turn off what Claude Code asks by itself, a suggestion after each turn and a recap minutes later, which would load it again.

![The setup: tools, local models, image models and providers](docs/screenshots/setup.png)

## Agents

Each project has a button to start a task. A single button sits beside Margot's mark. Two sit there when they fit. As the board narrows, the model's mark takes the place of its name first, then the projects can show just their icons. When even those no longer fit, the two buttons sit under the views with their names. More projects sit under the views or, in a wide window, beside them. The form proposes the model and the effort, for this agent alone, and a title, the task staying `General`, or `General 2` beside another, until it is renamed. The card goes to In progress with its agent. The plus of In progress opens the same form with the project to choose, Open an agent on a card without one, in Priority or In progress, opens it for that card, its icon on a pile, in any column, opens one for all its cards, and the round arrow of the panel to start an agent over, on the model it ran on unless another is chosen. On a task of `tasks.json`, the agent starts with its role and the task's title alone, as a system prompt, so that `/clear` gives a blank conversation that still knows its project, and waits for the owner's first words; on one of the trackers or of `notes.json`, it first says where the task stands, and waits for the owner's go before any change. The agent of a pile is given all its tasks at once, and says in what order it would take them. Each is told to carry its task through to its end: its parts and what they find on its subject are their own steps, never new tasks, and what waits for the owner stays in one entry. A click on a card shows the agent it has.

<img src="docs/screenshots/launch.png" width="620" alt="The form that starts a task in a project, with the models to choose from">

Margot's own agent alone lasts without a task, in every workspace, its mark beside the model menu: it starts in Margot's folder, changes the page or the workspace's `workspace.json` as it is asked, by the rules of `skills/margot`, then restarts Margot. It costs nothing before its first message.

The square with a plus in the panel makes a task of the conversation shown: its title is asked in place of the panel's, and the card goes to In progress with this agent. The check in the panel closes the task of a card, and for any other agent the conversation, once a question is answered: the agent stops, and Margot's own starts blank next time. The second line lists the local models in memory, the agents by the title of their card, and the other sessions of the workspace: those started in a terminal window stay there. The icon is the project, its dot the state: green works, and no longer beats once the turn is over and a shell or a Monitor still runs, amber waits for the owner. An agent that is idle or stopped has none, and its line fades. Its row, its card and the panel say how long the agent has been in that state, in the same colours.

- The menu at the top right chooses the model and the effort that the form proposes first, and those of the agents that start without it: Margot's own, and those that close or rename a task. `MODELS` in `workspace.py` names the largest model of each family, pinned to its version: edit it when a new one comes out. A model that cannot open an agent, its tool not set up or its provider gone, gives way to the first that can, and one with nothing left of its week too, for the agents that close or rename a task.
- Its button says, beside the model's mark, what is left of the week on its plan, and on hover when that limit starts over; each line of the menu, and of the form, says it for its own model. It is the plan's weekly limit, or the model's own when it has less left. Margot asks each tool every five minutes while a page shows, through Claude Code's `/usage`, Codex's app server and `agy usage`, none of which uses a model. A plan without a weekly limit shows nothing.
- Claude's models run in `claude --bg`, with `worktree.bgIsolation` off: Claude Code would keep a background session out of the shared checkout, where the owner wants their work and where the trackers close. Margot also turns it off in the `.claude/settings.local.json` of each workspace's folder, unless the owner set it there, so that a session started there without it, by hand or by an older Margot, still writes the board's files. A `gpt-` model runs in Codex and a `gemini-` one in Antigravity (`agy`), which have no background sessions: `hosted.py` keeps each one in a private tmux (`tmux -L margot ls`), reads its state from its terminal's title, and resumes it from `hosted.json`.
- Antigravity takes no system prompt, so a Gemini agent on a task of `tasks.json` starts in its project's folder, whose AGENTS.md gives the role.
- The panel is the real terminal, drawn by xterm.js: questions and permission prompts are answered there. Use the browser's paste shortcut (⌘V on a Mac, Ctrl+V elsewhere) or drop a file on the panel. An image or a file reaches the agent by its path. Margot keeps a copy for a day, in `handed/`, beside the list of workspaces, where only the owner reads it. What the mouse selects in the terminal goes to the clipboard of the computer that shows the page once its button is let go, wherever the agent runs: the page lets an agent write there only within five seconds of the owner's last act in the panel, and never read it. The bar on its left sets its width, kept for each workspace as a share of the window, and a double click gives back the automatic one, which grows as columns fold. The page fits the width left beside it, down to 340 px: the columns of Tasks that no longer fit take another row, then pile up, a folded one as a bar. Hiding it, or restarting Margot, leaves the agent running; closing the task or the conversation stops the agent, takes it off `claude agents` and hides the panel, the conversation staying in `claude --resume`. The page keeps its last six views drawn, and the server their `claude attach` with what it drew meanwhile, so coming back to one is instant; a view no page reads closes after ten minutes.
- The panel's icon or title opens the list of the agents, those that wait for the owner first, then the tasks whose agent is off, and a line goes straight to it. Those that run in the other workspaces follow, each with the name of its workspace, which a click opens on that agent. Hide folds them away, a choice kept for each workspace.
- The page's address names the view and the agent open in it, as `/work/tasks/1a2b3c4d`: it opens both again, after a reload or in another tab, and going back returns to the one before. A task keeps it when it is renamed, and takes another when its agent starts over.
- The microphone at the end of the line under the prompt, or ⌘⇧D (Ctrl+Shift+D off the Mac), types what the owner says into the prompt, unsent, in the browser's language, and stops after 30 seconds without a word. On a phone, the one in the message writes there. The page sends its sound to Margot, which transcribes it on this computer, whatever the browser: with Apple's speech model on macOS 26 or later, through `dictate.swift`, compiled at its first use with Apple's command line tools, and elsewhere with Vosk's, through `dictate.py`, on Linux and Windows. A missing model is offered for download, once: macOS fetches Apple's, and Margot fetches Vosk's library from PyPI and its model, each checked against its digest, into its cache folder. On ARM Linux, Vosk needs `libatomic1`.
- Permissions are the owner's own settings. The page answers only to a browser that has its key, on this computer and, once `margot phone` has run, on the owner's own devices, and takes orders only from itself: another account of this computer, or a container, reaches its port too. On a Mac, `margot` brings the key to the browser it opens. Any other browser asks once for a code, which `margot key` prints and which lasts ten minutes. The key is in `key.json`, beside the list of workspaces, where only the owner reads it, and `margot key new` changes it, which shuts out every browser, a lost phone's first. Margot keeps its port through a restart. While it is stopped, another account could take that port and pose as the page, to the phone too: on a computer that others use, leave it running.

<img src="docs/screenshots/models.png" width="420" alt="The menu of models and efforts"> <img src="docs/screenshots/workspaces.png" width="420" alt="The menu of workspaces">

<img src="docs/screenshots/dictation.png" width="600" alt="A prompt dictated to the agent">

## Phone

```bash
margot phone        # draws the code to scan, and first sets up Tailscale with you
margot phone mac    # mac: the name this computer takes in Tailscale
margot phone off    # back to this computer alone
```

Tailscale runs on the computer and on the phone, signed in to one account. `margot phone` installs it with its official installer once you agree, has you sign in by a first code, then draws the one of the page: scan it, and add the page to the home screen. The computer stays on, awake and running Margot. On a computer without a screen, `margot` alone does the same.

- Several computers stand side by side on the phone, each with its own icon and its own key, or in one page, as told further down. One without a screen takes its name in Tailscale there, and a colour other than the logo's: `margot phone work blue` chooses both, among orange, blue, graphite and green, for any computer.
- The setup works from the phone, for a server that nobody sits at: a button opens the page where a tool signs in, and a field takes the code that this page gives. The terminal waits ten minutes for a phone that has gone to that page.
- On a Linux computer without a screen, `margot phone` adds a line to the crontab that starts Margot with it, and `margot phone off` removes it.
- Tailscale carries the page between the owner's devices, encrypted, and names who asks for it. Margot answers only the login that ran `margot phone`, at the address it was given, both kept in `phone.json` beside the list of workspaces: anyone else gets a 403, and nothing is on the internet. The phone also gives a code, once in its browser, which the QR code does, and once on the home screen, which keeps its own key: an icon first opened within ten minutes of the page does it by itself, and any other asks for the code that `margot key` prints.
- A phone is lost: `margot key new` shuts it out, with every other browser, which each ask for a code again. Remove it from Tailscale too.
- The address has a certificate, and certificates are public: give the computer a name that says nothing. Run `margot phone` again once its name or its account changes.
- An agent fills the screen, a finger scrolls it, its icon or title goes to another one, and going back closes it. Under it, a message is typed, or dictated to its microphone, beside the keys that a phone's keyboard lacks or keeps for the message. The message goes to the prompt as a paste, and Enter follows only once the prompt shows it, so that a question never takes it for its answer: one that has a line to write on holds it there, until Enter.
- An image pasted in the message goes to the prompt at once, as one pasted on the terminal of a computer does, and the message sent next follows it. Sent empty, the message sends what the prompt holds.
- A finger that rests on the terminal selects a word, with the phone's own handles and its menu to copy: the agent goes on under the words selected, and shows again once they are copied or the finger touches elsewhere. While the keyboard is open, a first press closes it and the next one selects.
- A finger that holds a card still for a moment lifts it, and carries it to another place or another column: the page and the column under it roll near their edges.
- An arrow or the backspace goes on while it is held, the backspace by whole words after a second. A message that the up arrow brings back is corrected so: erase what is wrong, move to where the rest goes, and write that as the message, which is sent with what the prompt holds.
- An agent open on two devices is drawn for the one used last.

### By a relay

```bash
margot phone relay <relay>   # joins a relay by the invitation that it asks for, then draws the code to scan
margot phone relay           # draws another code, for one more phone
margot phone relay new       # another address and another key: every phone is out
margot phone relay off       # leaves the relay
margot phones                # lists who was let in, and margot phones remove <name> turns one away at once
```

A relay is a server that passes the page on, with nothing to install on the phone. None is open to the public yet, and its program is not in this repository. What the computer does of it is, so that anyone can read what stands between the internet and their agents:

- The relay can neither read the page nor open it. It passes on what comes for the computer's address, which TLS says in clear, and TLS ends in Margot, by a certificate whose key never leaves the computer. The DNS leaves that name to the computer's own account at Let's Encrypt, so that nobody else has a certificate made for it.
- A phone comes in once by a code, and makes a passkey: from then on, the page opens with a face, a finger or the phone's code, once a day. Behind that door, Margot still asks for its own key, which comes by a code from the computer alone: whoever has the owner's Apple or Google account meets it.
- Margot looks from outside, about every hour, that nobody else answers at its address or has a certificate for its name. Otherwise it leaves the relay by itself, with every phone, until its owner has it back there in a terminal. It asks Cloudflare for the DNS and Cert Spotter for the public logs of certificates.
- A phone is lost: turn it away, and take it out of the Apple or Google account that shares its passkey.

<img src="docs/screenshots/phone.png" width="280" alt="The tasks of a workspace on a phone"> <img src="docs/screenshots/phone-agent.png" width="280" alt="An agent on a phone, with the keys and the message under it">

## Several computers

```bash
margot add https://work.example.ts.net:4790/_key/ABCDE-FGHIJ   # the address that margot phone gives on the other computer, with its code
margot remove work                                             # takes its workspaces out of this page
```

<img src="docs/screenshots/computers.png" width="420" alt="The menu of workspaces, those of a server under those of this computer">

The workspaces of the other computer join the menu of this one, under its name, or under the one given after its address. Their tasks, their agents, their terminals and what they show work as those of this computer do, here and on the phone that opens this page, and the search looks through them too.

- Add the server to your own computer, never the reverse: this one holds the other's key, in `others.json`, which only the owner reads, and gives it orders in the page's place, while the other one holds nothing of this one. This computer must be awake for the phone to reach the other through it.
- This Margot draws every page itself, on what the other one says: it takes data from there, never a page or a script.
- By a relay, the address is the one that `margot phone relay` draws there. This computer then takes no other key than the one that answered that day, and has a line of its own in `margot phones`.
- A computer that does not answer is marked away, its page says so, and both come back by themselves. `margot key new` on a computer shuts out the ones that show it, until they add it again.
- A phone is lost: `margot key new` on each computer that it opens by itself.
- The setup, the models and the week left on each plan are those of the computer whose workspace is open. What is dictated is written down on this one.

## License

MIT, in `LICENSE`. `vendor/` holds xterm.js and its addons, under their own MIT license.
