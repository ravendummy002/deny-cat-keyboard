[![make.fun · u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7](https://make.fun/badge/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7.svg)](https://make.fun/bounty/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7?utm_source=github&utm_medium=readme&utm_campaign=u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7)
[![rank](https://make.fun/badge/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7/ravendummy002/deny-cat-keyboard/rank.svg)](https://make.fun/bounty/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7)
[![reward](https://make.fun/badge/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7/ravendummy002/deny-cat-keyboard/reward.svg)](https://make.fun/bounty/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7?utm_source=github&utm_medium=readme&utm_campaign=u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7)

# Deny Everything: The Cat on the Keyboard

One frame, one suspect. A huge orange tabby is sitting directly ON the
keyboard, one paw planted flat on a cluster of glowing keys, the other
raised in the universal "wasn't me" gesture with the toe beans out. The
monitor behind it glows with the evidence: `ASDFJKL; QWERTY!@# ZXCVBNM$%`
and a deeply suspicious `HELLO????`. The cat, meanwhile, stares straight
at you with enormous innocent eyes, raised brows, a tiny "o" mouth, and
one ear folded back. It denies everything.

Built for the make.fun bounty
[u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7](https://make.fun/bounty/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7).

## How it works

`main.py` uses only the Python standard library — no Pillow, no assets,
no downloaded anything. It implements its own supersampling raster
canvas (2x, box-downsampled for anti-aliasing) with span-filled
ellipses, polygons, rounded rectangles, thick polylines, arcs, alpha
glows, and a hand-defined stroke font for the gibberish and key labels.
The PNG is written by hand with `zlib` + `struct`.

## Run

```sh
python3 main.py            # writes /output/entry.png (or $MAKEFUN_OUTPUT_DIR / $OUTPUT_DIR)
python3 main.py out.png    # explicit output path for local testing
```

Output: exactly one 1024x1024 PNG, well under 1 MiB.

## License

MIT
