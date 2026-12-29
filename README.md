<img src="src/roonevis/panel/web/logo.svg" width="72" alt="">

# Roonevis (رونویس)

A desktop app that turns long Persian recordings, such as classroom lessons, into complete Persian text files. It is made for people who don't want to deal with technology: the window speaks Persian or English, and one setup file prepares everything.

Made by [n9e6y](https://n9e6y.com).

Recordings are transcribed on your own computer. You can also choose an online service, one run at a time.

> **Early version (0.1).** The whole path works, from dropping in files to reading the text, and it is tested with synthetic recordings. It has not been measured on real classroom speech yet, and on Windows, its main target, only automatic checks have run, on GitHub's computers.

## What it promises

- **Nothing is left out silently.** Every second of a recording is heard. Passages that look doubtful are highlighted, and one click plays that moment.
- **The words stay as they were transcribed.** No summarising, correcting or cleaning up. The only change is writing the Arabic letters ي and ك with their Persian codes, ی and ک. You can correct a text yourself, right where you read it, go back to the first version at any time, and save it as Word or PDF. A PDF needs Edge or Chrome on the computer.
- **Your recordings are only read.** They are never changed, moved or deleted.
- **Stopping is safe.** Work is saved every few seconds, so after a crash or a power cut it continues where it was.
- **Private by default.** Recordings leave your computer only if you choose online. By itself, the app only asks GitHub whether there is a new version. That question says nothing about you or your recordings.

## Install it on Windows

Download [Roonevis-Setup.exe](https://github.com/n9e6y/roonevis/releases/latest/download/Roonevis-Setup.exe), open it, choose Persian or English, and press «نصب» (Install). It needs 64-bit Windows 10 or 11 and no administrator password.

During setup it downloads two speech models (174 MB) from their makers' pages, [Shenava](https://huggingface.co/1saeed/sherpa-onnx-shenava-fa-115m-transducer-int8) and [TinyASR](https://huggingface.co/TelegramMessenger/TinyASR), and checks that they are the right ones. After that, the app works without internet. If the download fails, you can finish the setup and get them later, inside the app. TinyASR is used unless you choose Shenava in the settings. Nothing else has to be installed.

When there is a new version, the app says so at the top of the window. One click downloads it, checks it, installs it and opens the app again. Your texts, list and settings stay.

The file has no paid certificate, so Windows may say "Windows protected your PC". If you got it from the link above, choose "More info" and "Run anyway".

Uninstalling leaves your texts and recordings where they are.

## Try it from the source

You need [uv](https://docs.astral.sh/uv/). It installs everything into a `.venv` folder inside the project.

```
git clone https://github.com/n9e6y/speech-to-text-fa-panel.git
cd speech-to-text-fa-panel
uv sync
uv run roonevis panel --demo
```

Demo mode opens the real window with pretend engines. It needs no model and no key, and every recording gets the same sample text. To see your own recording there, put it in `bench/audio/`, download the model (below) and run `uv run python bench/sample.py`. It stays on your computer.

To transcribe for real, download the speech model once (at most 136 MB), then open the app:

```
uv run roonevis get-model            # --list shows the others it can use
uv run roonevis panel
```

Or work from the command line:

```
uv run roonevis transcribe lesson.m4a --out texts
uv run roonevis check
```

`check` describes your computer and measures how fast it can transcribe.

The recommended model, TinyASR, runs on an engine that you build once. This needs git and [Rust](https://rustup.rs). Without it, a copy from the source uses Shenava. The Windows setup already contains the engine.

```
uv run python native/tinyasr/build.py
uv run roonevis get-model tinyasr
```

## The two engines

| | On this computer | Online |
|---|---|---|
| Engine | [TinyASR](https://github.com/dkaraush/tinyasr), or [Shenava Koochik](https://huggingface.co/Reza2kn/Shenava-Koochik-v1.0-sherpa-onnx) through [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | [ElevenLabs](https://elevenlabs.io) Scribe v3, directly or through [OpenRouter](https://openrouter.ai/elevenlabs/scribe-v3) |
| Cost | Free | About $0.20 per hour of audio (December 2026) |
| Internet | Only to download the model | Needed |
| Your recording | Stays on your computer | Is sent to ElevenLabs, with an OpenRouter key by way of OpenRouter |

For online use you need your own ElevenLabs or OpenRouter key. The app recognises which one it is. Enter it in the app's settings or run `uv run roonevis key`. It is kept in your system's credential store, not in a file. The app shows the estimated cost before it sends anything. With an OpenRouter key it also shows the credit left, and sends nothing if that is not enough for the recording. Set a spending limit on the key itself.

A recording can have both texts, one from this computer and one from online. You switch between them where you read it, and each keeps its own corrections.

Recordings often contain other people's voices. Make sure you are allowed to record and transcribe them, especially before sending them online.

## How it works

1. The recording is decoded and cut into pieces of at most 18 seconds, in pauses where possible.
2. Each piece is transcribed with one extra second on both sides, and saved.
3. Neighbouring pieces are joined by comparing what both heard around the cut.
4. Doubtful passages are marked, and the text is written as a UTF-8 `.txt` file.

Online with an ElevenLabs key, the whole recording is sent as one small file, so steps 1 to 3 are not needed. OpenRouter stops a request after 60 seconds of work, so there a long recording goes in parts of 4 to 7 minutes. They are cut, saved and joined in the same way.

## Development

```
uv run pytest
```

The tests need no model and no internet. They use recordings made of tones whose exact "words" are known, so every word can be checked from the sound to the text.

`test_the_small_copy_is_complete_and_in_time` currently fails on Apple silicon: an audio decoder plays 0.18 seconds of an artificial tone too loudly.

| Path | What it is |
|---|---|
| `src/roonevis/` | The app: audio, cutting, joining, storage and the background worker |
| `src/roonevis/engines/` | The local and online engines, and the pretend ones |
| `src/roonevis/panel/` | The window: HTML, CSS and compiled scripts |
| `ui/` | The window's TypeScript source. `npm install && npm run dev` there shows it in a browser with pretend data |
| `native/tinyasr/` | Our change to the TinyASR engine, and the script that builds it. GPL-3.0 |
| `installer/` | The Windows setup. GitHub builds it and tries it: `.github/workflows/installer.yml` |
| `tests/` | The tests |
| `bench/` | A simulation that tries to break the joining rule, and a window that shows several local models side by side (`uv run python bench/compare.py`) |

## Licence

The code in this repository is under the MIT licence, see [LICENSE](LICENSE), except `native/tinyasr/`.

[TinyASR](https://github.com/dkaraush/tinyasr), its Persian model and our change to it are under the GNU General Public License, version 3 or later. The setup on the releases page contains that engine, so **the installed program as a whole is offered under the GPL, version 3 or later**. Its source is this repository at the same version, together with `tinyasr-source.zip` on the same releases page. A copy built without TinyASR contains none of it.

The setup is made with [Inno Setup](https://jrsoftware.org), with its Persian translation by Peyman Mohammadi (MIT). The IBM Plex Sans Arabic and Vazirmatn fonts are included under the SIL Open Font License. The Shenava model by Reza2kn is Apache-2.0 and is downloaded separately, in the [converted form](https://huggingface.co/1saeed/sherpa-onnx-shenava-fa-115m-transducer-int8) by 1saeed.
