# Plotter Hub

A browser-based control desk for iDraw and AxiDraw pen plotters. Drop an SVG onto the desk, prepare the job, and let your Raspberry Pi drive the plotter over USB. Once the Pi has the job, you can disconnect your workstation.

[![Plotter Hub control desk with a rosette in progress, three upcoming drawings, and pause and cancel controls](docs/images/dashboard.jpg)](docs/images/dashboard.jpg)

[Install on a Raspberry Pi](#install) · [Plan large SVGs locally](#preplanning-large-svgs) · [Architecture](#architecture) · [HTTP API](API.md)

## Using the control desk

Open `http://plotterhub.local` or your Pi’s hostname. The planning switch beneath the upload area controls which machine prepares the pen movements. The Raspberry Pi drives the plotter in both modes.

| Plan location | When to use it |
| --- | --- |
| **Plan on Pi** | Drop an ordinary SVG onto the desk and let the Pi prepare and run it. |
| **Plan locally** | For a dense drawing, use the [Windows laptop planner](#preplanning-large-svgs) to prepare the movements before sending the job to the Pi. |

Drop one or more SVGs onto the upload area. The dashboard separates the active
**Current** job from drawings **Up next**; the queue total includes both. Select
either row to open its setup page. You can also click the large **Plotter
Online** preview to jump directly to the current job.

| Job setup | App settings |
| --- | --- |
| [![Job setup with a fitted star drawing, layer checkboxes, paper orientation, and speed controls](docs/images/job-setup.jpg)](docs/images/job-setup.jpg) | [![Settings with language, units, plotter model, speed defaults, and optimization controls](docs/images/settings.jpg)](docs/images/settings.jpg) |
| Select the layers to draw, set paper size and margins, and adjust speed, scale, rotation, and offsets. The preview fits the drawing. **Reset** shows the whole sheet. | Choose your plotter model, language, and units. Save speed and path-optimization defaults for new jobs. **Advanced settings** includes pen-change pauses and update controls. |

### Follow the pen

On a rosette, several curves can cross the same patch of paper. To see which
pass the pen is making, look at the center panel. For a preplanned PLOB,
**black** shows the planned paths, **orange** traces completed pen-down
movement, and the small **pencil** marks the latest position reported by the
driver.

[![Early, middle and late views of a simulated rosette plot. Orange gradually covers the black paths as the pen advances.](docs/images/pen-trace.jpg)](docs/images/pen-trace.jpg)

<details>
<summary>Watch the simulated pen trace in motion</summary>

<p align="center">
  <img src="docs/images/plot-progress.gif" width="420" alt="The driver-reported pen cursor moves around a rosette as the planned black lines turn orange.">
  <br><em>Control desk preview with simulated plotter telemetry.</em>
</p>

</details>

To inspect the sheet between strokes, choose **Pause at Pen Lift**. The plotter finishes the current stroke before pausing, which helps avoid leaving a dot in the middle of a line. Use **Pause** when you need to request a stop immediately.

The orange overlay is deliberately client-side. The browser already has the
PLOB, so a Web Worker parses its polylines away from the UI thread and a canvas
reveals completed distance. The Pi never sends or retains a second copy of the
path coordinates; it sends only the current run revision, pen-down distance,
X/Y position, pen state, and lift count. This removes the former 10,000-path /
200,000-point live-trace cutoff.

Closing or refreshing the browser does not stop the plot. On reconnection the
browser fetches the PLOB and the current scalar progress, then reconstructs the
overlay. The driver can report motion slightly ahead of the physical pen.
After a job finishes, its trace stays visible while the job remains in the
queue. Restarting the Pi service currently clears the in-memory trace distance,
but a paused plot remains resumable from its on-disk checkpoint.

## Preplanned large-SVG workflow

This fork adds laptop-side planning for drawings that are too expensive to
prepare comfortably on a low-memory Raspberry Pi. The planner produces an
official, model-specific AxiDraw Plob; Plotter Hub validates it, reads its
embedded estimate, and sends it to the driver without repeating the expensive
SVG conversion on the Pi.

The complete laptop/Pi control and telemetry flow is documented under
[Architecture](#architecture).

Highlights added by this fork:

- Ordinary SVGs no longer require Inkscape layer metadata.
- A self-bootstrapping Windows planner keeps AxiDraw dependencies inside the repository.
- Preplanned files carry source dimensions, rotation metadata, and time/distance estimates.
- The Pi bypasses optimization, filtering, transforms, and preview planning for validated Plobs.
- A paused plot can safely adopt new XY and pen-lift motion settings before resuming.
- Large uploads stream to disk rather than being duplicated in Raspberry Pi memory.
- Once upload finishes, the laptop is optional: plotting, servo rests, pause,
  resume, cancel, and homing remain entirely on the Pi.

### Live camera view

The Control Desk keeps the drawing preview as its main view and shows a compact
landscape camera monitor directly underneath it. Capture runs only while the
dashboard tab is visible. PlotterHub detects Raspberry Pi CSI cameras and USB
V4L2 webcams, serving an 8 fps, 960 × 540 MJPEG feed to keep CPU and network
use bounded. If no camera is detected, the monitor provides a retry control
without starting a capture process.

### Long plots: servo rests and restart positioning

Each job has a **Servo cooling interval** under **Job Options**. Choose Off or
500, 1,000, or 2,000 pen lifts. PlotterHub counts actual down-to-up servo moves,
pauses immediately after the selected lift with the pen raised for three
minutes, and then resumes automatically. The default is 1,000 lifts. The
bottom control bar shows the remaining lift budget. Its single hand makes one
full revolution per configured lift interval: 250 of 1,000 lifts is a quarter
turn, 500 is a half turn, and the hand approaches twelve o'clock as the safe
pause approaches. During the pause the same hand becomes a cooling-progress
dial while the text counts down the three-minute break.

Every real down-to-up transition produces a lightweight `servo_lifts`
telemetry update. Those events are coalesced—if the browser is slow, only the
newest count matters—and they do not write `state.json` on every lift. The
durable queue count is still checkpointed periodically and at the rest
boundary.

Automatic rests keep the same USB session open so the XY motors retain their
holding state and the resumed run uses the same physical coordinate frame. The
motor state is checked again before motion resumes; if either motor lost power,
the job remains paused instead of risking an offset drawing. Each rest is also
a maintenance checkpoint: completed driver/digest objects and preview caches
are released, Python garbage collection runs, and Linux is asked to return
unused heap pages. The resulting resident-memory value is written to the
service log for long-run monitoring.

[![Three simulated states of the one-hand lift gauge: next rest, rest pending, and cooling](docs/images/lift-gauge-states.svg)](docs/images/lift-gauge-states.svg)

If a top-to-bottom preplanned plot is paused after part of the drawing was
missed, open **Queue → Job Setup** and drag the burgundy **Restart here** line
to the desired vertical position. The line can be placed anywhere on the
paper and snaps to the nearest valid drawing band. Moving it saves the new
restart point immediately; the normal **Resume** button on either the job view
or the Control Desk then continues from that point. If the line is not moved,
Resume uses the plotter's ordinary saved checkpoint. **Cancel** is unaffected.
The setup preview can be zoomed and dragged to inspect dense regions before
placing the restart line; its labels remain outside the artwork so they do not
cover paths.

[![Paused preplanned rosette with a draggable Restart here line across the preview](docs/images/restart-position.png)](docs/images/restart-position.png)

The restart line is intentionally limited to preplanned files whose paths are
ordered from top to bottom. Plotter Hub validates that ordering before changing
the resume data, so an arbitrary SVG cannot accidentally be resumed from an
unreliable vertical position.

## Background

One source of SVG transfer sketches for the plotter is [my paint-by-numbers project, which I wrote about on LinkedIn](https://www.linkedin.com/pulse/building-paint-by-numbers-tool-chatgpt-5-so-i-can-start-shankar-kumar-ympse/).

I didn't like that my iDraw H SE A3 plotter had to stay connected to my laptop to run a plot. Luckily it's compatible with the great [AxiDraw software](https://axidraw.com/), which can be installed on a Raspberry Pi — this repo is just a UI around [AxiDraw's Python library](https://axidraw.com/doc/py_api/).

I also had a look at [saxi](https://github.com/nornagon/saxi), but it didn't support the physical pause button on my iDraw. AxiDraw does recognize button presses, so Plotter Hub supports it: press the button once to pause, press it a second time to resume the plot. The same button also continues to the next layer when the plot is paused for a pen change.

**Upstream note:** the original Plotter Hub project was created with
[Claude Code](https://claude.com/claude-code). This fork preserves the upstream
MIT license and adds the preplanning and large-SVG workflow described above.

## Features

**Plotting**

- Drag-and-drop SVG upload; Inkscape layers parsed and selectable
- Staged plotting: optional pause between layers for pen changes
- Paper presets (A0–A5, B0–B5, Letter, Legal, Ledger, ANSI C–E, Custom) + orientation
- 4-sided margins and fit-content-to-page
- Conservative XY and pen-lift motion defaults with bounded per-job controls
- Lift-count servo cooling: off or every 500, 1,000, or 2,000 actual pen lifts; each three-minute rest auto-resumes
- Optional [vpype](https://vpype.readthedocs.io/) optimization (linemerge / linesimplify / linesort / reloop) before plotting; cached per job and reused across re-plots

**During the plot**

- Pre-plot estimate: time, pen-down distance, total distance, pen lifts
- Progress bar with remaining-time based on the estimate
- Current-job and up-next sections on the dashboard, both linking to job setup
- Live pencil cursor and orange completed-stroke overlay on the preview. For
  locally preplanned PLOBs, the browser reconstructs the trace in a Web Worker;
  the Pi retains and streams only scalar distance and position telemetry.
- Single-hand lift gauge for the next servo rest; it advances from live lift
  telemetry and becomes a cooling-progress dial during the three-minute rest
- UI Pause / Resume / Cancel — cancel returns to origin via `res_home`
- Zoomable, pannable job preview with a draggable restart line for choosing
  where a supported top-to-bottom preplanned plot resumes
- Physical pause button toggles: press to pause, press again to resume

**Operational**

- Runs as a systemd service under the user who invoked `install.sh`
- In-app self-update: checks GitHub for new releases and updates with one click (Settings → About & Updates), guarded so it never runs mid-plot or over local changes
- Plot worker runs in a thread; preview runs in a subprocess (cancel-killable)
- Live-trace geometry is held and rendered by the client, so artwork complexity
  does not add a second in-memory path copy on the Pi
- In-memory preview cache — same SVG + same params skips the ~20–30s planning pass
- Graceful shutdown on service stop: pauses any in-flight plot so the pen is raised and the resume SVG is flushed

**API**

- HTTP API for companion apps and scripts under `/api/v1/*`, secured with an auto-generated `X-API-Key`
- See [API.md](API.md) for the endpoint reference and `multipart/form-data` schema

## Requirements

- Raspberry Pi Zero 2 W, 3B+, or newer running Raspberry Pi OS Trixie (Debian 13) or Bookworm (Debian 12)
- An iDraw H SE A3, AxiDraw, or compatible EBB-based plotter on USB

Tested on a Raspberry Pi 3 Model B and a Raspberry Pi Zero 2 W, both running Raspberry Pi OS Lite (64-bit) — a port of Debian Trixie with no desktop environment (released 2026-04-21).

**Hardware notes:** both the Zero 2 W and the 3B+ are capable hosts — which one fits best depends on how you plot. The **Zero 2 W** draws the least power and is well suited to an always-on box; it boots and optimizes/plans a job roughly 40% slower than a **3B+**, but that overhead is negligible next to the plotting time itself. If you plot a lot and want snappier setup and preview times, the 3B+ is the more comfortable choice. There's little reason to go beyond it to a Pi 4 or 5 when this is the only thing running — the workload never uses the extra performance.

`install.sh` checks these prerequisites and aborts with a hint if any are missing:

- Python ≥ 3.11 (default on Bookworm and newer)
- Service user is a member of the `dialout` group (for `/dev/ttyACM0`)
- `avahi-daemon` is running (warning only — needed for `.local` hostname)

### Dependencies installed by the script

**apt packages** (idempotent — apt skips anything already present):

- [`python3`](https://www.python.org/)
- [`python3-venv`](https://docs.python.org/3/library/venv.html)
- [`python3-pip`](https://pip.pypa.io/)

**Python packages**, pip-installed into a project-local `venv/`:

- [`fastapi`](https://fastapi.tiangolo.com/)
- [`uvicorn[standard]`](https://www.uvicorn.org/)
- [`python-multipart`](https://github.com/Kludex/python-multipart)
- [`pyaxidraw`](https://axidraw.com/doc/py_api/) (from the Evil Mad Scientist [AxiDraw API zip](https://cdn.evilmadscientist.com/dl/ad/public/AxiDraw_API.zip))
- [`vpype`](https://vpype.readthedocs.io/) — invoked as a subprocess for optional pre-plot optimization

**System files** (written / overwritten on every run):

- `/etc/systemd/system/plotterhub.service` — templated from `systemd/plotterhub.service` with the invoking user and the repo path
- `/etc/sudoers.d/plotterhub-shutdown` — grants the service user NOPASSWD on `/sbin/shutdown` so the UI's shutdown button works
- `/usr/local/sbin/plotterhub-update` — root-owned self-update helper invoked by the UI's "Update now" button (templated from `scripts/plotterhub-update.in`)
- `/etc/sudoers.d/plotterhub-update` — grants the service user NOPASSWD on just that helper

### Assumed already present on Raspberry Pi OS

The script relies on these but does not install them: `sudo`, `apt`, `systemctl`, `ss` (from `iproute2`), `install`, `visudo`, plus `git`, `runuser`, and `systemd-run` (used by the self-update path). They ship with any stock Raspberry Pi OS install.

## Install

On a clean Raspberry Pi, as whichever user you want the service to run as. From your workstation, ssh in (replace the hostname/username with your Pi's):

```bash
ssh plotter@plotterhub.local
```

Raspberry Pi OS Lite doesn't ship with git, so install it first if needed, then clone and run the installer:

```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/expectopatronm/PlotterHub-Preplanned.git ~/PlotterHub
cd ~/PlotterHub
./install.sh
```

This fork is private by default, so cloning it requires GitHub authentication.
Alternatively, copy the checkout to the Pi as shown under **Development**.

The script is idempotent — re-run after `git pull` to update dependencies and restart the service. Concretely:

- apt install is a no-op when packages are already current
- The `venv/` directory is only created if it doesn't exist; otherwise it's reused
- `pip install -r requirements.txt` skips packages whose spec is already satisfied
- The systemd unit and sudoers rule are re-templated and re-written every time
- `systemctl daemon-reload` / `enable` / `restart` are safe to repeat

If a previous install is already running, the script stops it first so the port probe doesn't see its own listener as a conflict, then binds port 80 if free, else port 8080.

The systemd unit runs the server as the user who invoked `install.sh`, from the directory where the repo was cloned — no specific username is required, and the clone path isn't constrained.

When the script finishes it prints the URL to open in your browser.

### Install options

```bash
# Unattended install (pipes sudo password):
SUDO_PW='your-password' ./install.sh

# Set a different plotter model at install (default is 2, AxiDraw SE/A3):
PLOTTER_MODEL=1 ./install.sh
```

After install, the plotter model can also be changed from the UI (gear icon → Settings) and is persisted to `config.json`.

### Network and access

Plotter Hub has no built-in login — anyone who can reach its web port can upload, plot, change settings, update, or shut down the Pi. That's intentional for a trusted home LAN (like a network printer's web page), but it means you should **keep it on your local network and not port-forward it to the internet**. For remote access, put it behind a VPN such as [Tailscale](https://tailscale.com/) or WireGuard rather than exposing it directly. The `X-API-Key` only guards the `/api/v1/*` endpoints and is itself readable on the LAN — it's a scripting convenience, not a security boundary.

## Updating

Plotter Hub can update itself from the web UI, or you can update manually over ssh. The UI path is the convenient one — no terminal needed.

### From the UI (recommended)

When a newer version is published on `main`, a banner appears at the top of the page — **Update available: `<current>` → `<latest>`** — with **Update now** and **Skip**. The same controls, plus the current version, an availability badge, and a **Check now** button, live under **Settings → Advanced settings → About & Updates**.

- **Update now** pulls the latest version, re-runs `install.sh`, and restarts the service. The installer log streams live in a dialog and the page reconnects on its own once the new version is up (don't close the tab — it takes a minute or two).
- **Skip** hides the banner for that version; it comes back only when a *newer* version is released. You can still start the update later from Settings (the skip just suppresses the banner).
- The check follows the checkout's `origin` repository and is cached for an hour, so a freshly published release may not show immediately — **Check now** forces a fresh check. A private origin requires the Pi's service user to have GitHub access.

Updates are **refused while a plot is running** (wait until the queue is idle), and a second update can't start while one is already in progress. If the app folder has **local changes**, the update asks you to confirm before overwriting them — your settings, job queue, and uploads are always kept (they're gitignored, so `git reset` never touches them).

Under the hood: `install.sh` installs a small root-owned helper at `/usr/local/sbin/plotterhub-update` with a scoped NOPASSWD sudoers rule. When triggered it re-launches itself in a transient systemd unit so it survives the service restart, runs `git reset --hard` to the latest `main`, then re-runs `install.sh`. All output is written to `update.log`.

Set `PLOTTERHUB_REPO_URL` while running `install.sh` to override the update
source, for example when the project was copied to the Pi without its `.git`
directory.

If an update doesn't come back up, the cause is usually in `update.log` (or `journalctl -u plotterhub -n 50`); ssh in and re-run `./install.sh` to recover.

### Manually over ssh

ssh to the Pi, pull the latest version of the repository and re-run the installer:

```bash
cd ~/PlotterHub
git pull
./install.sh
```

`install.sh` is idempotent, so re-running it is the upgrade path — `apt` skips satisfied packages, `pip` only installs requirements that changed, and the systemd unit is re-templated and restarted. Your `config.json`, `state.json`, and everything under `uploads/` is gitignored and preserved across upgrades; the job queue rehydrates on service start. Uploaded SVGs accumulate in `uploads/` over time — enable *Delete on complete* in Settings, or clear old files periodically, so a small SD card doesn't fill up.

### Preplanning large SVGs

Large SVGs can be converted on a faster computer into AxiDraw's model-specific
Plob format. Plotter Hub recognizes these files, uses their embedded estimate,
and skips layer filtering, transforms, optimization, and Pi-side planning:

```powershell
.\tools\plan_svg.ps1 input.svg output.plob.svg -Model 2
```

The launcher is self-bootstrapping: it creates an isolated `.planner-venv`
inside the repository and installs the official AxiDraw Python API on first
use. It does not require AxiDraw software or an Inkscape extension to be
installed globally. Windows Python 3.12 (or a `python` command) and internet
access for the first run are required.

For a seamless browser workflow, start the local companion instead:

```powershell
.\tools\start_planner.ps1
```

Keep that terminal open and select **Plan locally** below the Plotter Hub upload
area. Open `http://127.0.0.1:38473/` so the companion can proxy the Plotter Hub
UI and keep local planning same-origin. The browser sends the source SVG only
to the companion; it returns a Plob and forwards that Plob to the Pi
automatically. No token is required. Direct Pi pages remain accepted from the
configured Plotter Hub origins for older browsers without local-network
restrictions.
**Plan on Pi** retains the original server-side workflow.

The localhost companion page is the supported route for **Plan locally** on
modern browsers, which block insecure LAN pages from calling loopback services.

Upload `output.plob.svg` normally. Geometry and optimization settings are fixed
by the digest, while plot speed, acceleration, pause, resume, and cancel remain
available. A Plob planned for another plotter model is rejected.

Before upgrading (either way), it's cleanest to wait until the queue is idle (or the active job is `paused` / `awaiting_pen_change`). If you do upgrade mid-plot via the manual path, the graceful-shutdown handler pauses the active job and queue persistence restores it as a resumable paused job on the next start.

## Architecture

Plotter Hub separates **preparation and visualization** from **execution and
safety**. The laptop can contribute its CPU and memory while it is connected,
but it is never part of the physical motion-control loop.

[![Plotter Hub split-responsibility architecture](docs/images/client-pi-architecture.svg)](docs/images/client-pi-architecture.svg)

### Responsibility split

| Component | Owns | Does not own |
|---|---|---|
| Laptop companion | Local SVG → model-specific PLOB conversion; same-origin proxy for modern browser local-network rules | Motor timing, servo commands, recovery |
| Browser | Queue UI, PLOB parsing in a Web Worker, canvas trace rendering, pen cursor, camera display, CPU/RAM/SWAP display | Plot continuity or safety decisions |
| Pi FastAPI service | Upload streaming, queue and settings, persistence, camera/metrics endpoints, HTTP API and WebSocket telemetry | Rendering the live path overlay |
| Pi plot worker | `pyaxidraw`, USB session, motion settings, lift counting, safe pause/resume, homing, motor-hold checks | Browser rendering |
| systemd | Starts and supervises `plotterhub.service` independently of any client | Job planning or plotting logic |

### Job lifecycle

1. **Plan locally** sends the source SVG to `planner_companion.py` on the
   workstation. The companion runs the official AxiDraw digest and returns a
   validated PLOB. **Plan on Pi** retains the original server-side path.
2. The browser uploads the finished file through Plotter Hub. Upload bodies are
   streamed to `uploads/`; they are not accumulated as another complete Python
   byte string.
3. The Pi validates the file, creates a queue record, persists `state.json`,
   and broadcasts the new state.
4. On **Plot**, the Pi opens the USB session and remains solely responsible for
   motion, the pen servo, physical-button handling, pauses, automatic rests,
   cancellation, and homing.
5. While plotting, the Pi publishes replaceable scalar telemetry. Position,
   trace distance, and lift-count messages are coalesced so a slow or missing
   browser cannot create an unbounded event backlog.
6. The browser combines that telemetry with its local PLOB geometry. Closing
   the tab or disconnecting the laptop merely removes the monitor; the Pi
   continues the job.

### Live trace data flow

The old implementation extracted up to 10,000 paths / 200,000 points from the
AxiDraw digest, copied them into Pi state, served them from `/plot-trace`, and
then rendered them in the browser. More complex jobs lost the overlay entirely
to protect Pi memory.

The current implementation stores only:

```json
{
  "job_id": "abc12345",
  "revision": 2,
  "distances": [1240.5, 82.0]
}
```

Distances are pen-down millimetres for each uninterrupted run. The browser
parses the uploaded PLOB in a Web Worker, builds cumulative polyline distances,
and paints only the newly completed range onto a canvas. A WebSocket tick is a
small scalar message, for example:

```json
{ "type": "plot_trace", "job_id": "abc12345", "revision": 2, "distance": 82.4 }
```

This keeps live-trace memory and rendering work on the client, removes geometry
from WebSocket traffic, and lets the feature work for the 95,430-path / roughly
one-million-point test PLOB used to verify the change.

### Persistence and reconnect behaviour

| Event | Result |
|---|---|
| Browser refresh or laptop disconnect | Plot continues; the UI reconnects, refetches the PLOB, and rebuilds the trace from current telemetry |
| Manual or automatic pause | A resume SVG is flushed to disk with the pen raised |
| Pi service restart while paused | Queue rehydrates from `state.json`; a valid resume SVG returns as a resumable paused job |
| Cancel | The driver writes a resume checkpoint, raises the pen, returns home with `res_home`, and marks the job cancelled |
| Browser cannot keep up with telemetry | Latest position/distance/lift value replaces the older pending value |

### Memory boundaries—and the remaining limitation

Completed changes reduce Pi memory pressure in several places:

- uploads stream directly to disk;
- preview calculation runs in a killable subprocess;
- optimization runs in a single-worker subprocess queue;
- the preview-result cache is capped and cleared at maintenance checkpoints;
- trace geometry is parsed and held by the laptop, not duplicated on the Pi;
- position, distance, and lift events are coalesced;
- safe pause/rest/layer/job boundaries run garbage collection and Linux
  `malloc_trim` where available.

One important limitation remains: the current `pyaxidraw` execution call still
loads and digests the active SVG/PLOB in Pi memory. The client-trace redesign
removes the *second* geometry copy, but it does not make AxiDraw execution
constant-memory. A future disk-backed streaming executor or bounded command
spool is required for that final step. The README intentionally does not claim
that work is complete.

### Technology map

| Layer | Implementation |
|---|---|
| Backend | Python 3.13, FastAPI, Uvicorn (`uvloop` + `httptools`) |
| Plotter control | `pyaxidraw` Python API (not the `axicli` CLI) |
| Optimization | `vpype` subprocess; single-worker queue and per-job cache |
| Frontend | Vanilla HTML + CSS + JavaScript, no build step |
| Client trace | Web Worker geometry parser + canvas incremental renderer |
| Transport | HTTP uploads/API + WebSocket state and coalesced telemetry |
| Process management | systemd (`plotterhub.service`) |
| Persistence | Uploaded and resume SVGs, `config.json`, and atomic `state.json` |

Key module layout:

```
app/
  main.py           # FastAPI UI/API routes, upload streaming, queue controls
  plot_worker.py    # plot + resume + homing worker thread,
                    # lift telemetry/rests, button/position polls, maintenance
  plan_queue.py     # single-worker eager preview/estimate queue
  optimize_queue.py # single-worker optimization queue and cache coordination
  preview_runner.py # subprocess entry point for pyaxidraw preview mode
  svg_optimize.py   # vpype subprocess wrapper for optional pre-plot optimization
  svg_utils.py      # PLOB validation, layer filtering, transforms, restart point
  state.py          # queue state + coalesced WebSocket telemetry
  camera.py         # CSI / USB camera detection and bounded MJPEG stream
  system_metrics.py # lightweight /proc CPU, RAM, and swap telemetry
  config.py         # plotter model config, persisted to config.json
  updates.py        # self-update: remote version check + guarded apply
static/             # control desk; Web Worker parser and canvas trace renderer
tools/
  plan_svg.py       # workstation SVG → PLOB planner
  planner_companion.py # localhost planner + reverse proxy to the Pi
systemd/            # plotterhub.service (template)
scripts/            # plotterhub-update.in (self-update helper template)
install.sh          # idempotent installer
uploads/            # gitignored; uploaded SVGs and per-stage filtered / resume files
```

### Recent architecture changes

| Version | Change |
|---|---|
| 1.5.8 | Added the localhost planning companion as a reverse proxy, avoiding modern Chrome private-network blocking while keeping local planning token-free and same-origin |
| 1.6.0 | Moved live-trace geometry parsing and rendering to the browser; Pi state and WebSocket traffic now contain scalar progress only |
| 1.6.1 | Replaced the decorative three-hand clock with a one-hand lift-budget gauge and added coalesced per-lift telemetry without per-lift disk writes |

## Development

The local source of truth is on your workstation; deploy to the Pi via rsync:

```bash
# Replace <user>@<host> with your Pi's ssh target, and ~/PlotterHub with
# the path where you cloned the repo.
rsync -avz --exclude=.git --exclude=venv --exclude='uploads/*' \
  -e ssh ./ <user>@<host>.local:~/PlotterHub/
ssh <user>@<host>.local '~/PlotterHub/install.sh'
```

`install.sh` detects that dependencies are already installed and just restarts the service.

Never restart the service mid-plot — Python can't kill a thread, so a SIGTERM during `plot_run` would strand the pen. On modern installs the graceful-shutdown handler mitigates this by pausing first, but it's still better to wait until `status` is `idle`, `completed`, `failed`, or `cancelled`.

## Known limitations

- No live progress while `plot_run` is in its ~18s pre-motion setup phase (EBB version query, servo init, path planning) — pyaxidraw doesn't expose progress events until motion starts.
- Exact orange stroke reconstruction currently requires a validated preplanned
  PLOB. A raw **Plan on Pi** job still reports the live pen cursor, but the
  browser does not have the driver's final ordered digest geometry.
- The browser-side trace removes the Pi's duplicate geometry copy, but
  `pyaxidraw` still loads the active execution document. Extremely large PLOBs
  can therefore still raise Pi RAM and swap usage until a streaming executor is
  implemented.
- Trace distance is held in memory rather than `state.json`; refreshing the
  browser is supported, but restarting the Pi service resets the orange overlay
  even though a paused job itself can still resume from disk.

## License

Released under the MIT License — see [LICENSE](LICENSE). Built around the AxiDraw Python API from Evil Mad Scientist (GPL-2.0), which is installed as a runtime dependency rather than bundled; the assembled system is therefore subject to GPL-2.0 terms. Optional path optimization uses [vpype](https://vpype.readthedocs.io/) (MIT, © Antoine Beyeler & Contributors), invoked as a separate subprocess and likewise installed as a runtime dependency.

Plotter Hub is an independent project and is not affiliated with, endorsed by, or supported by Evil Mad Scientist Laboratories. AxiDraw is a trademark of Evil Mad Scientist Laboratories.
