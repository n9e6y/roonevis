<p align="center"><img src="src/roonevis/panel/web/logo.svg" width="96" alt=""></p>

<h1 align="center">Roonevis (رونویس)</h1>

<p align="center">
  Long Persian recordings become complete Persian text files.<br>
  Free, private, and on your own computer.
</p>

<p align="center">
  <a href="https://github.com/n9e6y/roonevis/releases/latest/download/Roonevis-Setup.exe"><b>Download for Windows</b></a>
  &nbsp;·&nbsp; <a href="#install">Install</a>
  &nbsp;·&nbsp; <a href="#on-this-computer-or-online">Computer or online</a>
  &nbsp;·&nbsp; <a href="https://github.com/n9e6y/roonevis/releases">What's new</a>
</p>
<p align="center"><sub>64-bit Windows 10 or 11 &nbsp;·&nbsp; Persian and English menus</sub></p>

Roonevis is a free Windows app that turns long Persian recordings, such as classroom lessons, into complete Persian text files. It works on your own computer, without internet. It is made for people who don't want to deal with technology: one setup file prepares everything, and the window speaks Persian or English.

![Six recordings, and the choice between writing them on this computer or online](.github/pictures/choose.png)

## What it does

1. **Add recordings.** Drop files or whole folders on the window: phone recordings, MP3, M4A, WAV, video and more.
2. **Choose where they are written.** On this computer for free, or with an online service. You see an estimate of the time and the price first.
3. **Read and correct.** Places the app was not sure about are blue. A click plays that moment, and you can correct the text right there. While you listen, the text follows the sound. You can skip 15 seconds or play at double speed, and the drawing beside the text shows where the recording is loud or silent.

Each recording becomes a `.txt` file in `Documents\roonevis`, or in a folder you choose. You can also save it as Word, PDF or subtitles (`.srt`). A PDF needs Edge or Chrome. **Search** finds a word in all your texts and opens the recording at that moment.

![A text with doubtful places marked in blue, and the word being spoken, next to the sound](.github/pictures/read.png)

## What it promises

- **Nothing is left out silently.** Every second is heard. Sound that was not written, or was not clear, is marked.
- **It never rewrites the speaker.** No summarising, correcting or cleaning up. Its only change is to write the Arabic letters ي and ك as the Persian ی and ک.
- **Recordings are only read.** They are never changed, moved or deleted.
- **Stopping is safe.** After a crash or a power cut it continues where it was.
- **Private by default.** Sound leaves your computer only if you choose online. By itself, the app only asks GitHub whether there is a new version, and that question says nothing about you.

Speech recognition makes mistakes, also in places that are not marked. Listen again before you rely on an important sentence.

## Install

1. Download [Roonevis-Setup.exe](https://github.com/n9e6y/roonevis/releases/latest/download/Roonevis-Setup.exe) and open it. No administrator password is needed.
2. Choose Persian or English and press «نصب» (Install).
3. Stay connected while it downloads the two speech models (174 MB). This happens once. After that, the app works without internet.

**"Windows protected your PC"** can appear because the file has no paid certificate. If you downloaded it from the link above, choose "More info", then "Run anyway".

**Updates:** a new version is announced at the top of the window. The app downloads, checks and installs it after you agree. Version 0.4.0 and older can't do this: install the new setup over them once.

**Uninstalling** leaves your texts and recordings where they are.

## On this computer or online

| | On this computer | Online |
|---|---|---|
| Model | [TinyASR](https://huggingface.co/TelegramMessenger/TinyASR) (recommended) or [Shenava](https://huggingface.co/1saeed/sherpa-onnx-shenava-fa-115m-transducer-int8) | [ElevenLabs](https://elevenlabs.io) Scribe v3 |
| Cost | Free | About $0.20 per hour of sound (December 2026) |
| Internet | Not needed after the setup | Needed |
| Your sound | Stays on your computer | Is sent to ElevenLabs, directly or through [OpenRouter](https://openrouter.ai/elevenlabs/scribe-v3) |

Online needs your own ElevenLabs or OpenRouter key, entered in the settings. It is kept in the credential store of your system, never in a file. Set a spending limit on the key at the provider.

One recording can have both texts. You switch between them while reading, and each keeps its own corrections.

Recordings often contain other people's voices. Make sure you are allowed to record and transcribe them, especially before sending them online.

## For developers and coding agents

Python 3.12, a [pywebview](https://pywebview.flowrl.com) window with TypeScript and no framework, SQLite, and local speech models. Windows is the target. It also runs from source on a Mac.

### Run it from source

You need [uv](https://docs.astral.sh/uv/). Everything is installed into `.venv` inside the project.

```
git clone https://github.com/n9e6y/roonevis.git
cd roonevis
uv sync
uv run roonevis panel --demo      # the real window with pretend engines: no model, no key
```

To transcribe for real:

```
uv run roonevis get-model         # once: the model the app will use
uv run roonevis panel
```

TinyASR runs on an engine that is built once, with git and [Rust](https://rustup.rs). Without it, a copy from the source uses Shenava. The Windows setup already contains the engine.

```
uv run python native/tinyasr/build.py
uv run roonevis get-model tinyasr
```

### Commands

| Command | What it does |
|---|---|
| `uv run roonevis panel` | Opens the window. `--demo` for pretend engines |
| `uv run roonevis transcribe <file or folder> --out <folder>` | Transcribes without a window. `--engine online` sends the sound out and costs money |
| `uv run roonevis check` | Describes this computer and measures the speed |
| `uv run roonevis get-model --list` | The local models, and which one is used |
| `uv run roonevis key` | Saves the online key |
| `uv run roonevis update` | Downloads the newest setup. In the installed app it also installs it |
| `uv run pytest` | All tests, in a few minutes. No model, no key, no internet |
| `cd ui && npm install && npm run dev` | The panel in a browser with a pretend Python, at `http://localhost:5173`. It makes no files |
| `cd ui && npm run build` | Compiles the panel. Needed after every change in `ui/src/` |

### Where things are

| Path | What it is |
|---|---|
| `src/roonevis/cutting.py`, `joining.py`, `checks.py`, `editing.py`, `persian.py` | The rules for the text. Pure functions that know nothing of engines, storage or the window |
| `src/roonevis/worker.py`, `runner.py` | The background process that writes the texts, and what restarts it |
| `src/roonevis/store.py` | SQLite, the only source of truth |
| `src/roonevis/engines/` | One file for each engine, and two contracts: local ones hear a piece, online ones take a recording or long parts |
| `src/roonevis/panel/api.py` | Everything the window can ask from Python |
| `src/roonevis/panel/web/*.js` | Compiled from `ui/src/`. Don't edit them |
| `src/roonevis/tuning.py` | The adjustable numbers. `tuning.json` in the data folder overrides them |
| `src/roonevis/updates.py` | Finds and fetches a new version |
| `ui/src/words.ts`, `guide.ts` | Every sentence of the window, in Persian and English |
| `native/tinyasr/` | Our change to TinyASR and its build script. GPL-3.0 |
| `installer/` | The Windows setup |
| `tests/` | The tests. `tones.py` makes recordings whose exact words are known |
| `bench/` | Comparing models and joining rules. Never shipped |

The app keeps its database, models and logs in `%LOCALAPPDATA%\Roonevis` on Windows and in `~/.local/share/Roonevis` elsewhere. Set `ROONEVIS_HOME` to use another folder, for example for experiments.

### How a recording becomes text

1. It is decoded and cut into pieces of at most 18 seconds, in pauses where possible.
2. Each piece is transcribed with one extra second on both sides, and saved at once.
3. Neighbouring pieces are joined by comparing the words and times that both heard around the cut.
4. Doubtful places are marked, and the text is written as UTF-8.

With an ElevenLabs key, the whole recording is sent as one small file instead. OpenRouter stops after 60 seconds of work, so there a long recording goes in parts of 4 to 7 minutes, cut and joined in the same way.

### Rules a change must keep

1. No sound is dropped without a record of it, whatever its loudness, length or confidence.
2. The app never changes the words, apart from writing ی and ک for ي and ك. Only the reader does, and the first text can always come back.
3. Nothing is sent out unless online was chosen for that run. There is no telemetry, and no silent switch to an online engine.
4. A paid request is recorded before it is sent. If its outcome is unknown, the reader is asked. It is never simply sent again.
5. Stopping the process at any moment costs one piece of work at most.
6. Recordings are opened only for reading. Keys are never written to files, logs or the database.
7. Recordings, transcripts and models are never committed.

### Tests and releases

- Every push runs the tests on Windows (`.github/workflows/windows.yml`).
- `.github/workflows/installer.yml` builds the setup and tries it on a clean Windows: install, transcribe offline, update, uninstall. A tag `v*` publishes it.
- The version is in `src/roonevis/__init__.py` and `pyproject.toml`, and they must agree.
- Known failure: `test_the_small_copy_is_complete_and_in_time` fails on Apple silicon, because an audio decoder plays 0.18 seconds of an artificial tone too loudly. It passes on Windows.

## Licence

The code in this repository is under the [MIT licence](LICENSE), except `native/tinyasr/`.

[TinyASR](https://github.com/dkaraush/tinyasr), its Persian model and our change to it are under the GNU General Public License, version 3 or later. The setup contains that engine, so **the installed program as a whole is offered under the GPL, version 3 or later**. Its source is this repository at the same version, together with `tinyasr-source.zip` on the same releases page. A copy built without TinyASR contains none of it.

Also used: the [Shenava model](https://huggingface.co/Reza2kn/Shenava-Koochik-v1.0-sherpa-onnx) by Reza2kn (Apache-2.0), in the [converted form](https://huggingface.co/1saeed/sherpa-onnx-shenava-fa-115m-transducer-int8) by 1saeed, through [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx). The fonts IBM Plex Sans Arabic and Vazirmatn (SIL Open Font License). [Inno Setup](https://jrsoftware.org), with its Persian translation by Peyman Mohammadi (MIT).

Made by [n9e6y](https://n9e6y.com).
