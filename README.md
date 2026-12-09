# Word Hunt Solver

A solver for 4x4 Word Hunt boards, written in Python with PyQt5.

## Versions

| File | Notes |
| --- | --- |
| `word_hunt4.py` | Latest. Fast, animated, groups words into families (main word + easy variants on the same path). |
| `word_hunt3.py` | Previous iteration of the same design. |
| `word_hunt2.py`, `word_hunt.py` | Original solvers, kept for reference. |

## Running

```
pip install pyqt5
python word_hunt4.py
```

Type the 16 letters row by row; it solves on the 16th letter. Then:

| Key | Action |
| --- | --- |
| Space / Right | Next word family |
| Left | Previous family |
| Up / Down | Step through variants manually (pauses auto-cycling) |
| X | "The game rejected this word" - hides it forever (saved to `rejected_words.txt`) |
| Backspace | Edit the board |
| Esc / Enter | New board |
| F11 | Fullscreen |

## Building the executable

The `.exe` files and PyInstaller's `build/` and `dist/` folders are not kept in
the repo (about 37 MB each). Recreate them from the spec files:

```
pip install pyinstaller
pyinstaller word_hunt4.spec
```

The result is `dist/word_hunt4.exe`, a single file with the word lists and icon
bundled in. Use `word_hunt3.spec` or `word_hunt2.spec` for the older versions.

## Word lists

| File | Used by | Notes |
| --- | --- | --- |
| `wh3_words.txt` | v3, v4 | Dictionary, 168k words of 3-15 letters. |
| `frequent_words.txt` | v3, v4 | 20k common words, used to rank results. |
| `words.txt` | v1, v2 | Large general English list. |
| `lists/` | - | Collins Scrabble Words (2019). |

## License

Copyright (c) 2025 Roman Rossi. All Rights Reserved.

This code is the exclusive property of Roman Rossi. No part of this code may be used,
modified, distributed, or copied without the express written permission of Roman Rossi.
