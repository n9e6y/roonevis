# TinyASR in Roonevis

[TinyASR](https://github.com/dkaraush/tinyasr) by dkaraush and Telegram is one of the two engines that write on this computer. The engine and its models are under the [GNU General Public License, version 3 or later](LICENSE), with an [additional permission for app stores](LICENSE-EXCEPTION.md).

- `build.py` fetches the source at one fixed commit, applies `hear.patch` and builds the library.
- `hear.patch` is our change, made on 29 December 2026. It adds the function `tinyasr_hear`, which recognises all the sound it is given. Without it, a voice detector skips what it doesn't take for speech. The patch is under the same licence as TinyASR, not under the MIT licence of the rest of this repository.

The complete source of the library in a release is `tinyasr-source.zip`, next to the setup on the [releases page](https://github.com/n9e6y/roonevis/releases).

The Persian model is not here and not in the setup file. The setup downloads it from [its makers' page](https://huggingface.co/TelegramMessenger/TinyASR).
