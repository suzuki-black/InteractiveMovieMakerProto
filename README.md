# Interactive Movie Maker (prototype)

<p align="center">
  <img src="docs/media/title.png" width="640" alt="Title screen of the sample game, recorded in openMSX">
</p>

> ⚠️ **Work in progress.** Published for feedback and experimentation.
> **開発中の作品です。** フィードバックと実験のために公開しています。

A tool for making **interactive movie games for the MSX turboR**: write a short script, drop in ordinary MP4 files,
and get one MegaROM in which the player follows on-screen prompts while full-screen video and PCM sound keep playing —
the style of the laserdisc arcade games of the 1980s. The game in this repository, **『岬の灯』 (The Light on the Cape)**,
is a **sample** made with the tool: an opening, a title, ten scenes, a failure movie for each, and an end roll.

<table>
  <tr>
    <td><img src="docs/media/prompt.png" width="320" alt="A prompt in scene 1"><br><sub><b>PROMPT</b> — press the arrow in time / 出た矢印を時間内に押す</sub></td>
    <td><img src="docs/media/scene8.png" width="320" alt="Scene 8"><br><sub><b>SCENE 8</b> — the stormy sea / 嵐の海</sub></td>
  </tr>
  <tr>
    <td><img src="docs/media/intro.png" width="320" alt="Introduction"><br><sub><b>INTRO</b> — the lamp workshop / 灯具工房</sub></td>
    <td><img src="docs/media/endroll.png" width="320" alt="End roll"><br><sub><b>END ROLL</b> — not a video: text and pictures scrolled by the player / 動画ではなく、文字と絵を送る</sub></td>
  </tr>
</table>

<sub>The pictures were recorded in openMSX. The screen alternates two pictures 60 times a second; each image here is the average
of two frames, close to what the eye sees. / 画像は openMSX の録画です。画面は 2 枚を毎秒 60 回入れ替えているので、
目で見た感じに近くなるよう、2 コマを平均しています。</sub>

**Language:** [🇬🇧 English](#english) · [🇯🇵 日本語](#japanese)

---

<a name="english"></a>
## English

- [Overview](#overview)
- [Features](#features)
- [The half-dot shift](#the-half-dot-shift-sc3-pseudo-interlace)
- [Quick start](#quick-start)
- [Picture quality](#picture-quality)
- [Step by step](#step-by-step)
- [Making the videos](#making-the-videos)
- [Writing the script](#writing-the-script)
- [Choosing the compression](#choosing-the-compression)
- [Writing the end roll](#writing-the-end-roll)
- [The sample game](#the-sample-game)
- [Converting a single video](#converting-a-single-video)
- [Requirements](#requirements)
- [Running](#running)
- [Troubleshooting](#troubleshooting)
- [Testing](#testing)
- [Project structure](#project-structure)
- [Documentation](#documentation)
- [Scope & honest positioning](#scope--honest-positioning)
- [Credits](#credits)
- [License](#license)
- [Disclaimer](#disclaimer)

### Overview
- **What goes in:** a script (`game.toml`) and one MP4 per scene. **What comes out:** one MegaROM (`.rom`).
- **Platform of the games you make:** MSX turboR (R800, built-in PCM). RAM 256 KB is enough.
- **You can start without any video.** A missing video is replaced by a placeholder that shows its name and the time, so
  the whole game can be played and timed first, and the real videos swapped in one by one.
- **The script and the videos are separate.** Prompts, timing and branches live in the script; changing the difficulty or
  a prompt does not need the video to be converted again. (Changing `mode`, `fps`, `keep` or the compression does.)

### Features
- **Full-screen video with sound.** The sample runs at 20 fps with 11 kHz PCM.
- **Compression you choose per scene:** two stronger levels for the video (same picture) and a half-size one for the sound.
- **Two picture modes for games:** `sc4` (SCREEN 4, sharper, about 12 fps) and `sc3s` (SCREEN 3 with a *half-dot shift*:
  two pictures, offset by half a block, alternate 60 times a second and look like 128 × 96 cells).
- **Prompts are sprites, not part of the video.** Four arrows and a button, a time limit for each, faster blinking when time
  is short, and a sound for right and wrong.
- **Input is read 60 times a second**, independent of the video frame rate. Holding a key down does not count.
- **Branches:** a different scene on success, on failure, or per prompt; lives, retry points, game over.
- **End roll** in the half-dot shift, scrolled one dot at a time by the hardware.
- **The builder checks the script:** missing destinations, unreachable scenes, overlapping prompts, prompts past the end of a
  video, ROM size.
- **An automatic play test** plays every scene in openMSX, right and wrong, and compares the route with the script.

### The half-dot shift (SC3 pseudo-interlace)
SCREEN 3 is light enough for full-screen video, but it only has 64 × 48 blocks. `sc3s` makes it look finer:

1. For every frame the converter makes **two** SCREEN 3 pictures. The second one is meant to be seen half a block
   (2 dots) further, both across and down.
2. The player swaps them on every vertical blank, 60 times a second. Only three VDP registers change: R#4 (which picture),
   R#23 (down) and R#27 (across). The left 8 dots are masked to hide the edge.
3. The eye blends the two, so the blocks look like 128 × 96 cells. The converter chooses the colors of both pictures
   **together**, so that the blend is close to the original and the difference in brightness (the flicker) stays small.

The price is about 2.7 times the video data of plain SCREEN 3 (measured on one 20-second clip), and a slight flicker.

Using it here was suggested by suzuki-black. **We do not claim it is new:** alternating two shifted pictures is known from the
C64 (IFLI / MCI), Amiga demos have used a related trick that shifts pixels on alternate scanlines, and it may well have
been done on MSX before. If you know an earlier example, please tell us and we will add it here.
Notes and sources: [docs/調査_SC3ずらし表示.md](docs/調査_SC3ずらし表示.md) (Japanese).

### Picture quality
The same moment of the sample's introduction in every picture mode. The sizes are for these 3.5 seconds, sound included.

<table>
  <tr>
    <td><img src="docs/media/quality_original.png" width="256" alt="The original video"><br><sub><b>Original</b> — the MP4, 640 × 480</sub></td>
    <td><img src="docs/media/quality_sc3.png" width="256" alt="The same frame in sc3"><br><sub><b>sc3</b> — 24 fps, 29 KB. Coarse blocks; faces are lost</sub></td>
    <td><img src="docs/media/quality_sc3s.png" width="256" alt="The same frame in sc3s"><br><sub><b>sc3s</b> — 20 fps, 41 KB. Soft, like a low-resolution picture; flickers slightly</sub></td>
  </tr>
  <tr>
    <td><img src="docs/media/quality_sc4.png" width="256" alt="The same frame in sc4"><br><sub><b>sc4</b> — 12 fps, 70 KB. Sharp; ragged edges where three colours meet</sub></td>
    <td><img src="docs/media/quality_sc5.png" width="256" alt="The same frame in sc5"><br><sub><b>sc5</b> — 6 fps, 113 KB. Sharp and clean, 16 colours</sub></td>
    <td><img src="docs/media/quality_sc12.png" width="256" alt="The same frame in sc12"><br><sub><b>sc12</b> — 2 fps, 128 KB. Closest to the original colours</sub></td>
  </tr>
</table>

<img src="docs/media/quality_zoom.png" width="780" alt="The faces enlarged, in the original and in all five modes">

<sub>Recorded in openMSX, not on real hardware; a real screen looks softer. `sc3s` is the average of two frames, close to what the eye sees.
A still cannot show the price of the finer modes: `sc5` and `sc12` change the picture only 6 and 2 times a second.</sub>

- **Games can use `sc3s` and `sc4`.** Choose `sc3s` for action and for long games: it moves smoothly and takes the least space.
  Choose `sc4` when faces and small objects must be readable, or when flicker is not acceptable.
- **`sc3`, `sc5` and `sc12`** are only for [converting a single video](#converting-a-single-video).

**The stronger video compression does not change the picture.** The same `sc3s` frame, recorded with each setting: not one dot differs.

<img src="docs/media/quality_pack.png" width="780" alt="The same frame with pack none, lz and lzh: identical pictures of 41, 28 and 27 KB">

### Quick start
```bash
git clone https://github.com/suzuki-black/InteractiveMovieMakerProto.git && cd InteractiveMovieMakerProto
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```
```bash
make game GAME=demo
```
`games/demo` has no videos at all, so everything is a placeholder. The result is `dist/game_demo.rom`.

To make your own game, create a folder with a script, then build it the same way:
```
games/mygame/
  game.toml          the script
  clips/             s01.mp4, s01_miss.mp4 ...   (missing files become placeholders)
  roll/              ending.txt and its pictures and music (only if you use an end roll)
```
```bash
make game GAME=mygame
```
If pasmo is not on your path, add `PASMO=/path/to/pasmo` to every `make` command (see [Requirements](#requirements)).

### Step by step
1. **Write the script with no videos.** List the scenes, where each one leads, and a `placeholder` length for each. Run `make game`.
   Mistakes in the script are listed all at once, and no ROM is written until they are fixed.
2. **Play it with the placeholders.** They show the scene name and the time, so this is the moment to settle the prompts and the branches.
3. **Put in the videos one by one** as `clips/<name>.mp4` and run `make game` again. Only new or changed videos are converted;
   the others are reused from `build/`.
4. **Fit the prompts** to the finished videos (`at`, `window`, `pos`). This takes seconds, because no video is converted.
5. **Look at the size** in the build report. If the ROM does not fit the cartridge, see [Choosing the compression](#choosing-the-compression).
6. **Run the automatic play test** (`make game-check GAME=mygame`), then play it yourself and listen to the sound.

**Reading the build report.** It is printed (in Japanese) and saved as `dist/game_<name>.report.txt`:

```
ROM        : dist/game_main.rom  3760KB / 上限 8192KB(ascii16x)          size / limit of the mapper
クリップ:
  s03           18.00 秒  バンク  57〜  18 個  本物  圧縮 lz・音 4 ビット 11025Hz  271KB
```

| In the report | Meaning |
|---|---|
| `本物` / `仮の動画` / `エンドロール` | Real video / placeholder / end roll |
| `バンク 57〜 18 個` | Starts at bank 57 and takes 18 banks of 16 KB. Every video starts on a new bank |
| `圧縮 lz・音 4 ビット 11025Hz` | The compression, when it is not the default |
| `(前の変換を使い回し)` | Not changed, so the last conversion was reused |
| `見積り` | Expected ROM size once the placeholders are replaced. It assumes the default compression |
| `警告` | This scene is expected to fall behind the sound. See [Choosing the compression](#choosing-the-compression) |

**Another difficulty without touching the script:**
```bash
./msxvideo-cli game games/mygame/game.toml --difficulty hard --build build/game_mygame --out dist/mygame_hard.rom
```

### Making the videos
Any MP4 that ffmpeg can read works. Put it at `clips/<name>.mp4`, where `<name>` is the name of the scene in the script
(or its `clip`). The converter scales it to fit the 4:3 screen, chooses 16 colours for each video, and mixes the sound to mono.

**What suits this screen**

| Do | Why |
|---|---|
| 4:3, 20 fps or a multiple | No borders, no uneven frames. The sample is 640 × 480, 20 fps |
| Flat colours, clear outlines | Only 16 colours per video; gradients turn into bands |
| Make people at least half the screen high | One cell of `sc3s` is 1/128 of the width |
| No thin lines in the background | Lines thinner than a cell turn into flicker |
| Keep the camera and the background still | Only what changes is stored: smaller, and no dropped frames |
| No film grain, no camera shake | Every cell changes in every frame; the size can grow to three to five times |
| Use colours in steps of 1/7 | The MSX has 8 levels each of red, green and blue. Multiples of 36.4 come out exactly |
| Do not use yellow (`771`) | It is the colour of the prompts |
| Do not draw arrows into the video | The player draws them, so they can be moved or hidden |

**Timing.** Show the danger at least half a second before the prompt. Let the hero react about one second after the prompt
appears: the video does not wait for the key, so the reaction should start when most players have already pressed it.
Failure movies of 3 to 4 seconds keep retries quick.

**Three ways to make them**

1. **Animate still pictures with Python** (how the sample was made). `tools/anim_lib.py` has the parts: cutting figures out of a
   sheet, running and posing, a simple camera, light, splashes, and synthesized sound. Each `tools/anim_s*.py` is one scene, with
   two functions per cut: one returns the picture at time `t`, the other places the sounds. Copy one and change it.
   ```bash
   .venv/bin/python tools/anim_s10.py
   ```
2. **A video generator or an animation tool.** Ask for: *fixed camera, flat colours, clear outlines, plain unmoving background,
   no grain, 4:3*. Then set the prompts to match the finished video.
3. **Live action.** It works, but it is large and coarse. Prefer `sc4` and short scenes.

**Size.** With `sc3s` at 20 fps the sample needs about 15 KB per second including sound (343 seconds, 4.9 MB).
To fit more, see [Choosing the compression](#choosing-the-compression).

**Colours that must not change** (a red jacket that turns brown) can be fixed in the script with `keep`.

### Writing the script
A script is a TOML file: `[game]` once, then one `[node.<name>]` per scene.

```toml
[game]
mode = "sc3s"
fps = 20
lives = 3
first = "title"
gameover = "gameover"

[node.title]
loop = true                 # repeat until the button is pressed
start = "s01"

[node.s01]
placeholder = 12.0          # length while there is no video
miss = "s01_miss"
next = "ending"
keep = ["511"]              # always keep this red

  [[node.s01.cue]]
  at = 2.5                  # seconds from the start of the video
  window = 1.2              # time to press, in seconds
  press = "right"
  pos = [200, 90]           # centre of the arrow, in dots

  [[node.s01.cue]]
  at = 7.0
  press = "up"
  also = ["button"]         # this is right, too

[node.s01_miss]
next = "@retry"             # lose a life and go back to the retry point

[node.gameover]
skip = true
next = "title"

[node.ending]
roll = "ending.txt"
skip = true
next = "title"
```

**`[game]`**

| Key | Default | Meaning |
|---|---|---|
| `mode` | `sc4` | `sc4` or `sc3s`, for the whole game |
| `fps` | 12 | Frame rate of all videos. 12 suits `sc4`, 20 suits `sc3s` |
| `audio_rate` | 11025 | PCM rate in Hz (4000–15700) |
| `pack` | `none` | Stronger video compression: `none`, `lz` or `lzh`. See [Choosing the compression](#choosing-the-compression) |
| `audio_bits` | 4 | Sound compression: 4, or 2 for half the size and more noise |
| `lives` | 3 | 1–5 (up to 4 with `sc3s`) |
| `first` | first scene | Where the game starts |
| `gameover` | – | Where to go when no life is left. Needed if `@retry` is used |
| `difficulty` | `normal` | `easy`, `normal` or `hard`. Fixed when the ROM is built |
| `mapper` | `ascii16x` | `ascii16x` (8 MB), `ascii16` (4 MB) or `ascii8` (2 MB) |
| `grace` | 0.0 | Seconds added to every time limit, for displays with a delay |

**`[difficulty.easy]` / `[difficulty.normal]` / `[difficulty.hard]`**: `window` multiplies every time limit (1.5 / 1.0 / 0.6);
`prompt = "hide"` hides the arrows.

**`[node.<name>]`**

| Key | Meaning |
|---|---|
| `clip` | Name of the video, if it differs from the scene |
| `placeholder` | Length of the placeholder in seconds (5) |
| `next` | Where to go at the end. Without it, the game stops there |
| `loop`, `start` | `loop` repeats the video; the button goes to `start` and resets the lives. For titles |
| `skip` | The button jumps to `next` |
| `miss` | Where to go on a wrong key or when time runs out |
| `checkpoint` | Retry point. Scenes with prompts are retry points by default |
| `pack`, `audio_bits`, `audio_rate` | The same as in `[game]`, for this scene only. Scenes that share a `clip` must use the same values |
| `keep` | Up to 10 colours that must be in the palette, as `"RGB"` with digits 0–7 |
| `roll`, `music`, `speed`, `hold` | End roll, see below |

**`[[node.<name>.cue]]`** — up to 32 per scene

| Key | Default | Meaning |
|---|---|---|
| `at` | required | When the prompt appears, in seconds |
| `window` | 1.0 | Time limit in seconds, for `normal`. Between 0.1 and 4.2 after the difficulty and `grace` are applied |
| `press` | required | `up`, `down`, `left`, `right` or `button` |
| `also` | – | Other keys that count as right |
| `pos` | `[128, 96]` | Centre of the prompt: x 16–240, y 16–176 |
| `ok` | go on | Jump to another scene when right. Without it the video simply continues |
| `miss` | the scene's | A failure movie for this prompt only. Either this or the scene's `miss` is required |

**How input is judged:** keys pressed before the prompt are ignored; the right key within the time limit succeeds; a wrong key, two
directions at once, or no key fails.

**Destinations:** the name of a scene, or `@retry` (lose a life and return to the last retry point; with no life left, `gameover`).

**Fitting the script to a finished video:** play the MP4, write the moment the danger becomes visible as `at`, build, play, adjust. A long
scene can be split into two videos so that the second half is its own retry point.

### Choosing the compression
The default fits about 9 minutes into 8 MB. If that is enough, **change nothing**: it starts scenes fastest and copes best with heavy motion.
Otherwise there are four settings. Write them in `[game]` for everything, or in `[node.<name>]` for one scene, which wins.

| Setting | What it does | Price |
|---|---|---|
| `pack = "lz"` | Video at about 0.5–0.65 of its size. **The picture is identical** | The player needs time to unpack. Scenes start later |
| `pack = "lzh"` | A few percent smaller than `lz`. The picture is identical | Even more time to unpack |
| `audio_bits = 2` | Sound at half the size | More noise |
| `audio_rate = 8000` | Sound at 0.73 of the size (4000–15700 are possible) | Duller sound |

**What it gives.** The whole sample (343 seconds, `sc3s`, 20 fps), measured in openMSX:

| Setting | ROM | Per second | Wait when the scene changes |
|---|---|---|---|
| default | 5008 KB | 15 KB | 0.04 s |
| `lz` | 3760 KB | 11 KB | 0.09 s |
| `lzh` and `audio_bits = 2` | 2736 KB | 8 KB | 0.12 s |

**How long a game fits**, worked out from those figures (your videos will differ; more motion takes more):

| Mapper | default | `lz` | `lzh` and 2-bit sound |
|---|---|---|---|
| `ascii8`, 2 MB | 2 min | 3 min | 4 min |
| `ascii16`, 4 MB | 4.5 min | 6 min | 8.5 min |
| `ascii16x`, 8 MB | 9 min | 12 min | 17 min |

**Which one for which scene**

| Scene | Suggestion | Why |
|---|---|---|
| Everything fits already | default | Nothing to gain |
| The ROM is a little too big | `pack = "lz"` in `[game]` | The picture stays the same, and even the heaviest scene of the sample kept up (48 ms late at most) |
| Still or quiet: title, game over, conversations, end roll | `pack = "lzh"` | Little to unpack, so the extra few percent are free |
| A running hero, a big enemy, a moving background | `pack = "lz"` | With `lzh` the heaviest scene of the sample ran up to 0.36 s late |
| The whole screen keeps changing: live action, flashes, fast camera moves | `pack = "none"` | A test video like this ran 1 to 3 seconds late with `lz` and `lzh` |
| Short failure movies, when quick retries matter most | `pack = "none"` | The scene starts soonest, and short videos save little |
| Still too big after `lz` | `audio_bits = 2`, first where music and voices do not matter | Sound is about 40% of the sample. Listen to the result before you keep it |
| Music or voices in front | `audio_bits = 4` | Noise is easiest to hear here |

```toml
[game]
mode = "sc3s"
fps = 20
pack = "lz"                 # everywhere ...

[node.title]
pack = "lzh"                # ... except here: almost still

[node.s05]
pack = "none"               # ... and here: the whole screen moves

[node.s05_miss]
audio_bits = 2              # only the sound is changed; pack stays "lz"
```

**When a scene is too heavy**, the build prints a warning (`警告`) with the number of late frames and the longest delay. Use `lz` instead of `lzh`,
then `none`; or lower `fps`, which applies to the whole game. The sound never stops, and no frame is skipped: the picture runs late and then catches up.
A delay matters most around a prompt, because the prompts follow the clock and not the picture.

Packing makes the conversion slower, but only for the videos whose settings changed. Details of the measurements:
[docs/性能.md](docs/性能.md), section 1.5 (Japanese).

### Writing the end roll
Only with `mode = "sc3s"`. It is not a video: the builder lays text and pictures out in one tall strip, and the player scrolls it with
the VDP while the half-dot shift keeps running. In `roll/ending.txt`, one line is one line on the screen:

```
; a note, not shown
@lighthouse.png
# STAFF
DIRECTION
SOMEBODY

## THE END
```

| Line | Shown as |
|---|---|
| text | A line of text: A–Z, 0–9 and `- . , / : ! ' ? ( ) & +`, about 16 characters |
| `# text` | The same in blue, for headings |
| `## text` | Twice as large, about 8 characters |
| `@file.png` | A picture as wide as the screen (other alphabets can be drawn as a picture) |
| empty | A gap |

In the script: `roll` (the text file), `music` (any sound file, optional), `speed` (60, 30, 20 or 15 dots per second; default 30),
`hold` (seconds to stay on the last screen; default 4), and also `keep`, `skip` and `next`. Text, pictures and music go into `roll/`.

### The sample game
**『岬の灯』 (The Light on the Cape)** — the lighthouse on the cape goes out on a stormy night. The last ship has to pass the rocks before
dawn. Isari, an apprentice lamp-maker, puts a freshly repaired lamp core into a box and runs for the lighthouse, while a giant
shadow swallows the lights of the town one by one.

| Input | Action |
|---|---|
| Arrow keys / joystick | Move that way |
| Space / button | Use the hand lamp · start · skip |

Ten scenes, 50 prompts, 24 videos and an end roll. The story and the plan of each scene are in
[docs/企画_物語と10シーン.md](docs/企画_物語と10シーン.md), the script in [games/main/game.toml](games/main/game.toml).
To play it without building anything, get the ROM from [MisakiNoHi](https://github.com/suzuki-black/MisakiNoHi/releases).

```bash
make game GAME=main
```

### Converting a single video
The converter can also turn one MP4 into a ROM that just plays it, in more picture modes.

```bash
make player
```
```bash
./msxvideo-cli convert input.mp4 --mode sc3s --fps 20 --out build/movie
```
```bash
./msxvideo-cli pack --video build/movie --player player/build/player.bin --mapper ascii16 --out dist/movie.rom
```

| `--mode` | Picture | Frame rate used in the tests* |
|---|---|---|
| `sc3` | 64 × 48 blocks | 24 |
| `sc3s` | SCREEN 3 with the half-dot shift, 128 × 96 cells | 24 |
| `sc4` | 256 × 192, two colours per 8 dots | 12 |
| `sc5` | 256 × 212, 16 colours | 6 |
| `sc12` | 256 × 212, YJK | 2 |

<sub>* The highest rate that played without dropped frames for a flat-coloured animation in openMSX.</sub>

| Option of `convert` | Meaning |
|---|---|
| `--pack lz` / `lzh`, `--audio-bits 2`, `--audio-rate` | The same compression as in a game |
| `--keyframe-interval 0` | With `--pack`: only the first frame is stored whole. Smallest |
| `--chunk-align frame` | Without `--pack`: smaller when the whole picture changes often |
| `--size 256x192`, `--fit stretch` | Size of the picture, and stretching it instead of adding borders |
| `--no-audio` | Leave the sound out |

`pack --on-end loop` repeats the video. Here `pack` is the command that builds the ROM; `--pack` is the compression.
All options: `./msxvideo-cli convert --help`, `./msxvideo-cli pack --help`.

`make rom SRC=input.mp4 MODE=sc4` does all three steps at once and writes `dist/input_sc4.rom`, for `ascii16`.

### Requirements
- **To build** (also for `make test`): Python 3.11 or later (numpy, Pillow), [FFmpeg](https://ffmpeg.org/), [pasmo](https://pasmo.speccy.org/) 0.5.5, make.
  On macOS pasmo has to be built from source; pass its path with `make ... PASMO=/path/to/pasmo`.
- **To run:** an MSX turboR (FS-A1ST / FS-A1GT) or [openMSX](https://openmsx.org/) with a turboR machine. The turboR system ROM is
  copyrighted and is **not** included.
- **Cartridge:** games over 4 MB need an ASCII16-X cartridge. That mapper has only been tested in openMSX.

### Running
```bash
openmsx -machine Panasonic_FS-A1ST -carta dist/game_main.rom -romtype ASCII16-X
```
Use `-romtype ASCII16` or `ASCII8` for the other mappers.

### Troubleshooting
| What you see | What to do |
|---|---|
| A list beginning with `… に誤りがあります` | Mistakes in the script, one per line, with the scene they are in. No ROM was written |
| `ROM が …KB で、… の上限 …KB を超えます` | Too big for the mapper. Compress harder, shorten scenes, or use a larger `mapper` |
| `警告 … 絵が音から遅れる` | Too heavy to unpack in time. See [Choosing the compression](#choosing-the-compression) |
| `… の指示の受付時間が重なります` | Two prompts overlap. The `easy` time limits (1.5 times as long) are checked as well |
| `… へはどこからも行けません` | No scene leads there. Add a `next`, `ok` or `miss`, or remove the scene |
| A video is still a placeholder | The file name must be the scene name (or its `clip`) + `.mp4`, in `clips/` |
| Wrong colours on a small but important thing | Add the colour to `keep` |
| openMSX does not start the game | Give `-romtype` explicitly, and use a turboR machine |
| The sound is noisy | `audio_bits = 4`, and a higher `audio_rate` |

### Testing
```bash
make test
```
```bash
make game-check GAME=main
```
`make test` checks the converter and the script reader on the PC. `make game-check` needs openMSX: it presses the keys at the right (and wrong)
moments and compares every route with the script, on a machine with 256 KB of RAM. It runs on a copy of the openMSX settings.
It makes that machine from an openMSX definition called `My_FS-A1ST_512K` (a turboR with 512 KB) in `~/.openMSX/share/machines`;
if yours has another name, change `BASE_MACHINE` in `tools/openmsx_check.py`. It expects `ascii16x`; for the other mappers run
`tools/game_check.py` yourself with `--auto-romtype`.

### Project structure
```
msxvideo/      the tool: game.py (script → ROM), roll.py (end roll), convert.py, modes.py, codec.py, lz.py, adpcm.py, font.py
player/src/    the player (Z80/R800 assembly): video, PCM, unpacking, prompts, input, end roll
games/demo/    the smallest example: a script without videos
games/main/    the sample game: script, videos, end roll, and the artwork the videos are made from (ref/)
tools/         anim_*.py (make the sample's videos), game_check.py and openmsx_check.py (tests in openMSX)
experiments/   the first trial of the half-dot shift (not part of the tool)
tests/         tests on the PC
docs/          formats, measurements, design notes (Japanese)
```

### Documentation
In Japanese: [data format](docs/format.md) · [design of the interactive movie](docs/設計_インタラクティブムービー.md) ·
[measurements](docs/性能.md) · [the half-dot shift](docs/調査_SC3ずらし表示.md) · [story and scenes of the sample](docs/企画_物語と10シーン.md)

### Scope & honest positioning
- This is a **prototype of a tool**. The sample is there to show that a whole game can be made with it.
- The full sample has been tested **in openMSX only**. The title and two of its scenes were played once on real hardware (FS-A1ST, ASCII8 ROM).
- The stronger compression (`pack`, `audio_bits = 2`) has been tested in openMSX only, never on real hardware.
- `sc3s` alternates two pictures 60 times a second, so **the screen flickers slightly**, and some video converters and capture devices
  show horizontal stripes. If you are sensitive to flicker, use `sc4`. **The sample also has bright flashes:** please do not play it if
  you are sensitive to flashing light.
- No difficulty menu, no pause, and no "choose an answer" scenes yet. Joystick input is written but untested.

### Credits
- **Original Concept / Direction:** suzuki-black
- **Program / Story / Animation / Music / Sound:** Claude Code (Anthropic Claude) — all music and sound is synthesized by the scripts in `tools/`
- **Illustrations of the sample** (`games/main/ref/`): Microsoft Copilot (from briefs written with Claude Code: `docs/指示文_*.md`)
- **Tools:** Python, FFmpeg, pasmo, openMSX

### License
**MIT** © 2026 suzuki-black. See [LICENSE](LICENSE).

The illustrations of the sample were generated with Microsoft Copilot, then edited and animated for the game.

### Disclaimer
MSX and MSX turboR are trademarks of their respective owners; this project is not affiliated with them. The characters and places of the
sample are fictional. You are responsible for the rights to the videos you put into your own games.

---

<a name="japanese"></a>
## 日本語

**MSX turboR 用のインタラクティブムービーゲームを作るツール**の試作です。短い台本を書き、ふつうの MP4 を置くと、
全画面の動画と PCM の音が流れ続ける中で、画面の指示どおりに押して進むゲームが 1 本のメガROMになります。1980 年代の
レーザーディスクのゲームのような形式です。このリポジトリに入っているゲーム**『岬の灯』は、このツールで作った見本**です。

- [概要](#概要)
- [特徴](#特徴)
- [半ドットずらし](#半ドットずらしsc3-疑似インタレース)
- [はじめかた](#はじめかた)
- [画質の見比べ](#画質の見比べ)
- [作る手順](#作る手順)
- [動画の作り方](#動画の作り方)
- [台本の書き方](#台本の書き方)
- [圧縮の使い分け](#圧縮の使い分け)
- [エンドロールの書き方](#エンドロールの書き方)
- [見本のゲーム](#見本のゲーム)
- [動画 1 本だけを変換する](#動画-1-本だけを変換する)
- [動作環境](#動作環境)
- [実行](#実行)
- [困ったとき](#困ったとき)
- [確かめる](#確かめる)
- [ディレクトリ構成](#ディレクトリ構成)
- [ドキュメント](#ドキュメント)
- [位置づけ](#位置づけ)
- [クレジット](#クレジット)
- [ライセンス](#ライセンス)
- [免責](#免責)

### 概要
- **入れるもの:** 台本(`game.toml`)と、場面ごとの MP4。**できるもの:** メガROM 1 本(`.rom`)。
- **できたゲームの対応機種:** MSX turboR(R800、内蔵 PCM)。RAM は 256KB で動きます。
- **動画が無くても始められます。** 無い動画には、名前と時刻を大きく書いた仮の動画が入ります。先に全体を遊んで時間を決め、
  本物の動画は 1 本ずつ差し替えられます。
- **台本と動画は別です。** 指示・時間・分かれ道は台本にあるので、難しさや指示を変えても、動画の変換をやり直しません
  (`mode`・`fps`・`keep`・圧縮を変えたときは、やり直します)。

### 特徴
- **全画面の動画と音。** 見本は毎秒 20 コマ、11kHz の PCM です。
- **圧縮の強さを場面ごとに選べます。** 映像は画質の変わらない強い圧縮が 2 段階、音は半分の大きさになる圧縮が 1 つ。
- **ゲームに使える画面は 2 つ。** `sc4`(SCREEN 4。くっきり、12fps くらい)と `sc3s`(SCREEN 3 の**半ドットずらし**。
  半ブロックずらした 2 枚を毎秒 60 回入れ替え、128×96 升に見せる)。
- **指示はスプライト**で、動画には描き込みません。矢印 4 つとボタン、指示ごとの制限時間、残りが少ないと速くなる点滅、正解と失敗の音。
- **入力は毎秒 60 回読みます。** 動画のコマ数とは関係ありません。押しっぱなしは数えません。
- **分かれ道:** 正解・失敗・指示ごとに別の場面へ。残機、やり直しの地点、ゲームオーバー。
- **エンドロール:** 半ドットずらしのまま、ハードウェアで 1 ドットずつ送ります。
- **台本の誤りを、作るときに知らせます。** 無い行き先、行けない場面、重なった指示、動画の長さからはみ出す指示、ROM の大きさ。
- **自動の通し試験:** openMSX で全部の場面を正解・失敗の両方で遊び、台本どおりに進むかを比べます。

### 半ドットずらし(SC3 疑似インタレース)
SCREEN 3 は全画面の動画を流せるほど軽い代わりに、64×48 ブロックしかありません。`sc3s` は、これを細かく見せます。

1. 変換ツールが、1 コマにつき SCREEN 3 の絵を **2 枚**作ります。2 枚目は、縦横に半ブロック(2 ドット)ずらして見せる前提の絵です。
2. 再生ツールが、垂直帰線のたびに(毎秒 60 回)2 枚を入れ替えます。書き換える VDP のレジスタは、R#4(どちらの絵か)・
   R#23(縦のずらし)・R#27(横のずらし)の 3 つだけです。端が見えないように、左の 8 ドットは隠します。
3. 目の中で 2 枚が混ざり、128×96 升に見えます。混ざった色が元の絵に近く、2 枚の明るさの差(ちらつき)が小さくなるように、
   変換ツールが 2 枚の色を**いっしょに**決めます。

その代わり、映像のデータは普通の SCREEN 3 の約 2.7 倍になり(20 秒の動画 1 本での実測)、画面が少しちらつきます。

この表示は suzuki-black の提案で取り入れました。**新しい技法だと言うつもりはありません。** ずらした 2 枚を交互に出す方法は
C64(IFLI / MCI)で知られていて、Amiga のデモにも、走査線 1 本おきに点をずらす近い手法があります。MSX でも、すでに誰かが
やっているかもしれません。先の例をご存じでしたら、教えてください。ここに書き足します。
調べたことと出典: [docs/調査_SC3ずらし表示.md](docs/調査_SC3ずらし表示.md)

### 画質の見比べ
見本の導入の同じ瞬間を、5 つの画面で並べました。大きさは、この 3.5 秒の、音も入れた値です。

<table>
  <tr>
    <td><img src="docs/media/quality_original.png" width="256" alt="元の動画"><br><sub><b>元の動画</b> — 640×480 の MP4</sub></td>
    <td><img src="docs/media/quality_sc3.png" width="256" alt="同じコマの sc3"><br><sub><b>sc3</b> — 24fps、29KB。升が大きく、顔は分からない</sub></td>
    <td><img src="docs/media/quality_sc3s.png" width="256" alt="同じコマの sc3s"><br><sub><b>sc3s</b> — 20fps、41KB。低い解像度の絵のようにやわらかい。少しちらつく</sub></td>
  </tr>
  <tr>
    <td><img src="docs/media/quality_sc4.png" width="256" alt="同じコマの sc4"><br><sub><b>sc4</b> — 12fps、70KB。くっきり。3 色が集まる所で縁が乱れる</sub></td>
    <td><img src="docs/media/quality_sc5.png" width="256" alt="同じコマの sc5"><br><sub><b>sc5</b> — 6fps、113KB。くっきりして乱れもない。16 色</sub></td>
    <td><img src="docs/media/quality_sc12.png" width="256" alt="同じコマの sc12"><br><sub><b>sc12</b> — 2fps、128KB。元の色にいちばん近い</sub></td>
  </tr>
</table>

<img src="docs/media/quality_zoom.png" width="780" alt="顔のあたりを拡大した、元の動画と 5 つの画面">

<sub>openMSX の録画です(実機ではありません。実機の画面は、もっとやわらかく見えます)。`sc3s` は、目で見た感じに近くなるよう 2 コマを平均しています。
細かい画面の引き換えは、静止画では分かりません。`sc5` は 1 秒に 6 回、`sc12` は 2 回しか絵が変わりません。</sub>

- **ゲームに使えるのは `sc3s` と `sc4`** です。動きの多い場面や長いゲームには `sc3s`。なめらかに動き、いちばん小さく収まります。
  顔や小さな物をはっきり見せたいとき、ちらつきを避けたいときは `sc4` です。
- **`sc3`・`sc5`・`sc12`** は、[動画 1 本だけを変換する](#動画-1-本だけを変換する)とき用です。

**映像の強い圧縮では、画質は変わりません。** 同じ `sc3s` のコマを設定ごとに録画して比べたもので、違う点は 1 つもありません。

<img src="docs/media/quality_pack.png" width="780" alt="pack が none・lz・lzh の同じコマ。絵は同じで、大きさは 41KB・28KB・27KB">

### はじめかた
```bash
git clone https://github.com/suzuki-black/InteractiveMovieMakerProto.git && cd InteractiveMovieMakerProto
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```
```bash
make game GAME=demo
```
`games/demo` には動画が 1 本もなく、全部が仮の動画です。`dist/game_demo.rom` ができます。

自分のゲームは、フォルダを作って台本を置き、同じように作ります。
```
games/mygame/
  game.toml          台本
  clips/             s01.mp4、s01_miss.mp4 …(無いものは仮の動画になる)
  roll/              ending.txt と、その絵・曲(エンドロールを使うときだけ)
```
```bash
make game GAME=mygame
```
pasmo がパスに無いときは、どの `make` にも `PASMO=/path/to/pasmo` を付けます([動作環境](#動作環境))。

### 作る手順
1. **動画なしで台本を書く。** 場面を並べ、行き先と、仮の長さ(`placeholder`)を書いて `make game` を実行します。
   台本の誤りはまとめて表示され、直すまで ROM はできません。
2. **仮の動画のまま遊ぶ。** 場面の名前と時刻が出るので、指示の数や分かれ道は、この段階で決めます。
3. **動画を 1 本ずつ入れる。** `clips/<名前>.mp4` に置いて、もう一度 `make game`。変換するのは新しい動画と変わった動画だけで、
   ほかは `build/` にある前の結果を使います。
4. **指示を動画に合わせる。** `at`・`window`・`pos` を直します。動画の変換が無いので、数秒で作り直せます。
5. **大きさを見る。** カートリッジに入らなければ、[圧縮の使い分け](#圧縮の使い分け)へ。
6. **自動の通し試験**(`make game-check GAME=mygame`)をしてから、自分でも遊び、音も聞きます。

**作ったときの報告の読み方。** 画面に出るほか、`dist/game_<名前>.report.txt` にも残ります。

```
ROM        : dist/game_main.rom  3760KB / 上限 8192KB(ascii16x)
クリップ:
  s03           18.00 秒  バンク  57〜  18 個  本物  圧縮 lz・音 4 ビット 11025Hz  271KB
```

| 表示 | 意味 |
|---|---|
| `本物`・`仮の動画`・`エンドロール` | 動画の種類 |
| `バンク 57〜 18 個` | 16KB のバンクの 57 番から 18 個を使う。どの動画も、新しいバンクの頭から始まる |
| `圧縮 lz・音 4 ビット 11025Hz` | 圧縮の設定。既定のままなら出ない |
| `(前の変換を使い回し)` | 変わっていないので、前の結果を使った |
| `見積り` | 仮の動画を本物に替えたときの ROM の大きさ。圧縮は既定として計算する |
| `警告` | 絵が音から遅れそうな場面。[圧縮の使い分け](#圧縮の使い分け)を参照 |

**台本を変えずに、別の難しさの ROM を作る:**
```bash
./msxvideo-cli game games/mygame/game.toml --difficulty hard --build build/game_mygame --out dist/mygame_hard.rom
```

### 動画の作り方
ffmpeg が読める MP4 なら何でも使えます。`clips/<名前>.mp4` に置きます。`<名前>` は台本の場面の名前(`clip` を書いたときはその名前)です。
4:3 の画面に収まるように縮め、動画ごとに 16 色を選び、音はモノラルにします。

**この画面に向いた動画**

| すること | 理由 |
|---|---|
| 4:3、20fps かその倍数 | 余白が出ず、コマの間隔がそろう。見本は 640×480・20fps |
| 平らな色、はっきりした線 | 1 本に 16 色だけ。なめらかな色の変化は縞になる |
| 人物は画面の高さの半分以上 | `sc3s` の 1 升は、画面の横の 128 分の 1 |
| 背景に細い線を入れない | 1 升より細い線はちらつきになる |
| カメラと背景を止める | 変わった所だけを記録するので、小さくなり、コマも飛びにくい |
| ざらつきと手ぶれを入れない | 全部の升が毎コマ変わり、3〜5 倍の大きさになることがある |
| 色は 7 分の 1 刻み | MSX の色は赤・緑・青が 8 段階。36.4 の倍数なら、ぴったり同じ色で出る |
| 黄色(`771`)を使わない | 矢印の色 |
| 動画に矢印を描かない | 矢印は再生するときに重ねる。描き込むと、動かすことも隠すこともできない |

**時間の決め方。** 危ないものは、指示が出る 0.5 秒以上前から見せます。主人公がよけ始めるのは、指示が出てから約 1 秒後にします。
動画はキーを待たずに進むので、たいていの人が押し終えたころに動き出すと自然です。失敗の動画は 3〜4 秒にすると、やり直しが早くなります。

**作り方は 3 つ**

1. **静止画を Python で動かす**(見本の作り方)。`tools/anim_lib.py` に部品があります。1 枚の絵からの切り抜き、走りとポーズ、かんたんなカメラ、
   光、水しぶき、効果音の合成です。`tools/anim_s*.py` が 1 場面ずつで、カットごとに「時刻 `t` の絵を返す関数」と「音を置く関数」を書きます。
   1 つ写して書き換えるのが早道です。
   ```bash
   .venv/bin/python tools/anim_s10.py
   ```
2. **動画の生成 AI やアニメーションのソフト。** 「カメラは固定、平らな色、はっきりした線、背景は無地に近く動かさない、ざらつき無し、4:3」と頼みます。
   できた動画に合わせて、台本の時刻を直します。
3. **実写。** 使えますが、大きく、粗くなります。`sc4` と短い場面を勧めます。

**大きさ。** `sc3s` の 20fps で、見本は音も入れて 1 秒約 15KB(343 秒で 4.9MB)でした。
もっと入れたいときは、[圧縮の使い分け](#圧縮の使い分け)を見てください。

**変わると困る色**(上着の赤が茶色になるなど)は、台本の `keep` で決められます。

### 台本の書き方
台本は TOML のファイルです。`[game]` を 1 つと、場面ごとに `[node.<名前>]` を書きます。

```toml
[game]
mode = "sc3s"
fps = 20
lives = 3
first = "title"
gameover = "gameover"

[node.title]
loop = true                 # ボタンが押されるまでくり返す
start = "s01"

[node.s01]
placeholder = 12.0          # 動画が無い間の長さ(秒)
miss = "s01_miss"
next = "ending"
keep = ["511"]              # この赤は必ず残す

  [[node.s01.cue]]
  at = 2.5                  # 動画の頭からの秒
  window = 1.2              # 押せる時間(秒)
  press = "right"
  pos = [200, 90]           # 矢印の中心(ドット)

  [[node.s01.cue]]
  at = 7.0
  press = "up"
  also = ["button"]         # これも正解

[node.s01_miss]
next = "@retry"             # 残機を 1 減らして、やり直しの地点へ

[node.gameover]
skip = true
next = "title"

[node.ending]
roll = "ending.txt"
skip = true
next = "title"
```

**`[game]`**

| 項目 | 既定 | 内容 |
|---|---|---|
| `mode` | `sc4` | `sc4` か `sc3s`。ゲーム全体で 1 つ |
| `fps` | 12 | 全部の動画のコマ数。`sc4` は 12、`sc3s` は 20 が目安 |
| `audio_rate` | 11025 | PCM のレート(Hz。4000〜15700) |
| `pack` | `none` | 映像の強い圧縮。`none`・`lz`・`lzh`。[圧縮の使い分け](#圧縮の使い分け)を参照 |
| `audio_bits` | 4 | 音の圧縮。4 か、大きさが半分で雑音の増える 2 |
| `lives` | 3 | 残機。1〜5(`sc3s` は 4 まで) |
| `first` | 最初の場面 | 始まりの場面 |
| `gameover` | なし | 残機が尽きたときの行き先。`@retry` を使うなら要る |
| `difficulty` | `normal` | `easy`・`normal`・`hard`。ROM を作るときに決まる |
| `mapper` | `ascii16x` | `ascii16x`(8MB)・`ascii16`(4MB)・`ascii8`(2MB) |
| `grace` | 0.0 | 全部の制限時間に足す秒数。表示が遅れる画面のため |

**`[difficulty.easy]`・`[difficulty.normal]`・`[difficulty.hard]`**: `window` は制限時間の倍率(1.5・1.0・0.6)。
`prompt = "hide"` で矢印を隠します。

**`[node.<名前>]`**

| 項目 | 内容 |
|---|---|
| `clip` | 動画の名前。場面の名前と違うときに書く |
| `placeholder` | 仮の動画の長さ(秒。既定 5) |
| `next` | 終わったときの行き先。無ければそこで止まる |
| `loop`・`start` | `loop` は動画をくり返す。ボタンで `start` へ行き、残機も元に戻る。タイトル用 |
| `skip` | ボタンで `next` へ飛ばせる |
| `miss` | 違う入力・時間切れのときの行き先 |
| `checkpoint` | やり直しの地点。指示のある場面は、書かなくてもそうなる |
| `pack`・`audio_bits`・`audio_rate` | `[game]` と同じ項目を、この場面だけ変える。同じ `clip` を使う場面では、そろえる |
| `keep` | 必ず使う色。`"RGB"` を 0〜7 の数字で、10 色まで |
| `roll`・`music`・`speed`・`hold` | エンドロール(下の節) |

**`[[node.<名前>.cue]]`**(1 つの場面に 32 個まで)

| 項目 | 既定 | 内容 |
|---|---|---|
| `at` | 必須 | 指示を出す時刻(秒) |
| `window` | 1.0 | 制限時間(秒。`normal` のとき)。難しさの倍率と `grace` を足した後で 0.1〜4.2 秒 |
| `press` | 必須 | `up`・`down`・`left`・`right`・`button` |
| `also` | なし | ほかに正解にする入力 |
| `pos` | `[128, 96]` | 指示の中心。x 16〜240、y 16〜176 |
| `ok` | そのまま続ける | 正解のときに別の場面へ飛ぶ |
| `miss` | 場面の `miss` | この指示だけの失敗の行き先。場面の `miss` と、どちらかは要る |

**判定:** 指示が出る前の入力は無視します。時間内に正しい入力で正解。違う入力、2 方向の同時押し、時間切れは失敗です。

**行き先:** 場面の名前か `@retry`(残機を 1 減らして、最後のやり直しの地点へ。残機が無ければ `gameover` へ)。

**できた動画に合わせる手順:** MP4 を見て、危ないものが見える時刻を `at` に書き、作って、遊んで直します。長い場面は動画を 2 本に分けると、
後半だけをやり直しの地点にできます。

### 圧縮の使い分け
既定の圧縮で、8MB におよそ 9 分入ります。足りているなら、**何も変えないのがいちばん**です。場面の始まりがいちばん早く、激しい動きにも強いからです。
足りないときは、次の 4 つがあります。`[game]` に書くと全体に、`[node.<名前>]` に書くとその場面だけに効きます(場面のほうが優先)。

| 設定 | 効き目 | 引き換え |
|---|---|---|
| `pack = "lz"` | 映像がおよそ 0.5〜0.65 倍。**画質はまったく同じ** | 戻す時間が要る。場面の始まりが遅くなる |
| `pack = "lzh"` | `lz` より数 % 小さい。画質は同じ | 戻す時間がさらに要る |
| `audio_bits = 2` | 音が半分の大きさ | 雑音が増える |
| `audio_rate = 8000` | 音が 0.73 倍の大きさ(4000〜15700 を選べる) | 音がこもる |

**どのくらい縮むか。** 見本全体(343 秒、`sc3s`、20fps)を openMSX で測った値です。

| 設定 | ROM | 1 秒あたり | 場面が替わるときの待ち |
|---|---|---|---|
| 既定 | 5008KB | 15KB | 0.04 秒 |
| `lz` | 3760KB | 11KB | 0.09 秒 |
| `lzh` と `audio_bits = 2` | 2736KB | 8KB | 0.12 秒 |

**どのくらいの長さが入るか。** 上の値からの計算です。動画によって変わり、動きが多いほど短くなります。

| マッパー | 既定 | `lz` | `lzh` と 2 ビットの音 |
|---|---|---|---|
| `ascii8`(2MB) | 2 分 | 3 分 | 4 分 |
| `ascii16`(4MB) | 4 分半 | 6 分 | 8 分半 |
| `ascii16x`(8MB) | 9 分 | 12 分 | 17 分 |

**場面ごとの選び方**

| 場面 | おすすめ | 理由 |
|---|---|---|
| 今のままで入っている | 既定 | 変えても得が無い |
| ROM が少しはみ出す | `[game]` に `pack = "lz"` | 画質が変わらない。見本でいちばん重い場面も間に合った(遅れは最大 48ms) |
| 動きが少ない: タイトル、ゲームオーバー、会話、エンドロール | `pack = "lzh"` | 戻す量が少なく、数 % の得がそのまま残る |
| 主人公が走る、大きな敵が出る、背景が動く | `pack = "lz"` | `lzh` では、見本でいちばん重い場面が最大 0.36 秒遅れた |
| 画面全体が変わり続ける: 実写、閃光、速いカメラ | `pack = "none"` | このような試験動画では、`lz`・`lzh` で 1〜3 秒遅れた |
| 短い失敗の動画で、やり直しの早さを優先する | `pack = "none"` | いちばん早く始まる。短いので、縮めても得は小さい |
| `lz` にしても、まだ入らない | `audio_bits = 2`。曲や声が主役でない場面から | 見本では音が全体の約 4 割。必ず聞いてから決める |
| 曲や声を聞かせる | `audio_bits = 4` | 雑音がいちばん目立つ |

```toml
[game]
mode = "sc3s"
fps = 20
pack = "lz"                 # 全体は lz

[node.title]
pack = "lzh"                # ほとんど動かないので、もう少し縮める

[node.s05]
pack = "none"               # 画面全体が動くので、強い圧縮は使わない

[node.s05_miss]
audio_bits = 2              # 音だけ変える。pack は全体の lz のまま
```

**重すぎる場面**には、作るときに、遅れるコマの数といちばん長い遅れを添えて `警告` が出ます。`lzh` なら `lz` に、それでも出るなら `none` にします。
`fps` を下げる手もありますが、ゲーム全体に効きます。間に合わないときも、音は途切れず、コマも飛びません。絵が遅れて、あとで追いつきます。
指示は絵ではなく時刻に合わせて出るので、遅れがいちばん困るのは指示の前後です。

強い圧縮を使うと変換に時間がかかりますが、やり直すのは設定を変えた動画だけです。測り方と細かい数値は [docs/性能.md](docs/性能.md) の 1.5 にあります。

### エンドロールの書き方
`mode = "sc3s"` のときだけ使えます。動画ではありません。文字と絵を縦長の 1 枚に並べ、再生ツールが半ドットずらしを続けたまま VDP で送ります。
`roll/ending.txt` に、1 行を画面の 1 行として書きます。

```
; 覚え書き(出ない)
@lighthouse.png
# STAFF
DIRECTION
SOMEBODY

## THE END
```

| 行 | 出るもの |
|---|---|
| 文字 | 1 行の文字。英数字と `- . , / : ! ' ? ( ) & +`。約 16 字まで |
| `# 文字` | 青い字。見出し用 |
| `## 文字` | 2 倍の字。約 8 字まで |
| `@絵.png` | 画面の幅いっぱいの絵(日本語の文字は絵にして入れる) |
| 空の行 | すき間 |

台本の項目は、`roll`(文言のファイル)、`music`(曲。無くてもよい)、`speed`(1 秒に送るドット数。60・30・20・15、既定 30)、
`hold`(最後の画面で止まる秒数。既定 4)と、`keep`・`skip`・`next` です。文言・絵・曲は `roll/` に置きます。

### 見本のゲーム
**『岬の灯』** — 岬の灯台が、嵐の夜に消えた。町の人を乗せた最後の船が、夜明け前に岩場を通る。灯具工房の見習いイサリは、直したばかりの
「灯の芯」を箱に入れて灯台へ走る。行く先々で、大きな影が町の明かりを飲みこんでいく。

| 入力 | 動き |
|---|---|
| カーソルキー・ジョイスティック | その向きへ動く |
| スペース・ボタン | 手灯りを使う・始める・飛ばす |

10 シーン、指示 50 個、動画 24 本とエンドロールです。話と場面の計画は [docs/企画_物語と10シーン.md](docs/企画_物語と10シーン.md)、
台本は [games/main/game.toml](games/main/game.toml) にあります。
遊ぶだけなら、できあがった ROM を [MisakiNoHi](https://github.com/suzuki-black/MisakiNoHi/releases) から入手できます。

```bash
make game GAME=main
```

### 動画 1 本だけを変換する
MP4 1 本を、再生するだけの ROM にもできます。画面の種類はこちらのほうが多くあります。

```bash
make player
```
```bash
./msxvideo-cli convert input.mp4 --mode sc3s --fps 20 --out build/movie
```
```bash
./msxvideo-cli pack --video build/movie --player player/build/player.bin --mapper ascii16 --out dist/movie.rom
```

| `--mode` | 画面 | 試験で使った fps ※ |
|---|---|---|
| `sc3` | 64×48 ブロック | 24 |
| `sc3s` | SCREEN 3 の半ドットずらし。128×96 升 | 24 |
| `sc4` | 256×192、横 8 ドットに 2 色 | 12 |
| `sc5` | 256×212、16 色 | 6 |
| `sc12` | 256×212、YJK | 2 |

<sub>※ 平らな色のアニメーションを openMSX で再生して、コマを飛ばさずに出せた値。</sub>

| `convert` の項目 | 内容 |
|---|---|
| `--pack lz`・`lzh`、`--audio-bits 2`、`--audio-rate` | ゲームと同じ圧縮 |
| `--keyframe-interval 0` | `--pack` と一緒に使う。全体を記録するのが最初のコマだけになり、いちばん縮む |
| `--chunk-align frame` | `--pack` を使わないとき。画面全体がよく変わる動画で小さくなる |
| `--size 256x192`、`--fit stretch` | 絵の大きさと、余白を付けずに引き伸ばす指定 |
| `--no-audio` | 音を入れない |

`pack --on-end loop` でくり返し再生になります。`pack` は ROM を作る命令、`--pack` は圧縮の指定で、別のものです。
全部の項目は `./msxvideo-cli convert --help` と `./msxvideo-cli pack --help` で見られます。

`make rom SRC=input.mp4 MODE=sc4` なら、上の 3 つをまとめて行い、`dist/input_sc4.rom`(`ascii16`)を作ります。

### 動作環境
- **作るとき**(`make test` も同じ)**:** Python 3.11 以上(numpy・Pillow)、[FFmpeg](https://ffmpeg.org/)、[pasmo](https://pasmo.speccy.org/) 0.5.5、make。
  macOS では pasmo をソースから作り、`make … PASMO=/path/to/pasmo` で場所を渡します。
- **遊ぶとき:** MSX turboR(FS-A1ST / FS-A1GT)か、turboR の機械を用意した [openMSX](https://openmsx.org/)。本体の ROM は著作物なので、
  このリポジトリには**入っていません**。
- **カートリッジ:** 4MB を超えるゲームには ASCII16-X が要ります。この形式は openMSX でしか確かめていません。

### 実行
```bash
openmsx -machine Panasonic_FS-A1ST -carta dist/game_main.rom -romtype ASCII16-X
```
ほかの形式では `-romtype ASCII16` か `ASCII8` にします。

### 困ったとき
| 出るもの・起きること | 直し方 |
|---|---|
| `… に誤りがあります` で始まる一覧 | 台本の誤り。1 行に 1 つ、場面の名前つきで出る。ROM はできていない |
| `ROM が …KB で、… の上限 …KB を超えます` | 圧縮を強くする、場面を短くする、大きい `mapper` にする |
| `警告 … 絵が音から遅れる` | 戻すのが間に合わない。[圧縮の使い分け](#圧縮の使い分け)へ |
| `… の指示の受付時間が重なります` | 2 つの指示が重なっている。`easy` の長い制限時間(1.5 倍)でも調べている |
| `… へはどこからも行けません` | その場面へ進む `next`・`ok`・`miss` を書くか、場面を消す |
| 動画を置いたのに、仮の動画のまま | `clips/` の中で、場面の名前(または `clip`)+ `.mp4` になっているか |
| 小さいけれど大事な物の色が違う | その色を `keep` に書く |
| openMSX でゲームが始まらない | `-romtype` を付け、turboR の機械で起動する |
| 音の雑音が気になる | `audio_bits = 4` にし、`audio_rate` を上げる |

### 確かめる
```bash
make test
```
```bash
make game-check GAME=main
```
`make test` は、変換と台本の読み取りを PC だけで確かめます。`make game-check` は openMSX が要ります。正しい時刻と間違った時刻にキーを送り、
RAM 256KB の機械で、進み方が台本と同じかを全部比べます。openMSX の設定は写しを使います。
この機械は、`~/.openMSX/share/machines` にある `My_FS-A1ST_512K`(RAM 512KB の turboR)の定義から作ります。名前が違うときは
`tools/openmsx_check.py` の `BASE_MACHINE` を直してください。`ascii16x` の ROM が前提なので、ほかの形式では `tools/game_check.py` を
`--auto-romtype` 付きで直接実行します。

### ディレクトリ構成
```
msxvideo/      ツール: game.py(台本 → ROM)、roll.py(エンドロール)、convert.py、modes.py、codec.py、lz.py、adpcm.py、font.py
player/src/    再生ツール(Z80/R800 アセンブリ): 映像、PCM、高圧縮の展開、指示、入力、エンドロール
games/demo/    いちばん小さい例: 動画の無い台本
games/main/    見本のゲーム: 台本、動画、エンドロール、動画の元になる絵(ref/)
tools/         anim_*.py(見本の動画を作る)、game_check.py・openmsx_check.py(openMSX での試験)
experiments/   半ドットずらしの最初の試作(ツールの一部ではない)
tests/         PC での試験
docs/          データの形式、測定、設計の覚え書き
```

### ドキュメント
[データの形式](docs/format.md) ・ [インタラクティブムービーの設計](docs/設計_インタラクティブムービー.md) ・ [性能の測定](docs/性能.md) ・
[SC3 の半ドットずらし](docs/調査_SC3ずらし表示.md) ・ [見本の物語と場面](docs/企画_物語と10シーン.md)

### 位置づけ
- **ツールの試作**です。見本は、ゲーム 1 本を最後まで作れることを示すために入れています。
- 見本を通しで確かめたのは **openMSX だけ**です。実機(FS-A1ST、ASCII8 の ROM)では、タイトルと 2 つのシーンを 1 度遊びました。
- 強い圧縮(`pack`・`audio_bits = 2`)は openMSX だけで確かめていて、実機ではまだ動かしていません。
- `sc3s` は 2 枚を毎秒 60 回入れ替えるので、**画面が少しちらつきます**。変換機や録画の機械によっては、横じまが見えます。
  ちらつきが苦手な方は `sc4` を使ってください。**見本には強く光る場面もあります。** 光の点滅に敏感な方は、遊ばないでください。
- 難しさを選ぶ画面、一時停止、選択肢の場面はまだありません。ジョイスティックは作りましたが、確かめていません。

### クレジット
- **原案・ディレクション:** suzuki-black
- **プログラム・物語・アニメーション・音楽・効果音:** Claude Code(Anthropic Claude)。曲と音は、すべて `tools/` のスクリプトで合成したもの
- **見本のイラスト**(`games/main/ref/`): Microsoft Copilot(指示文は Claude Code と作成: `docs/指示文_*.md`)
- **制作の道具:** Python、FFmpeg、pasmo、openMSX

### ライセンス
**MIT** © 2026 suzuki-black。[LICENSE](LICENSE) を参照。

見本のイラストは Microsoft Copilot で生成し、ゲームのために加工して動かしたものです。

### 免責
MSX・MSX turboR は各権利者の商標で、このプロジェクトは各権利者と関係ありません。見本の人物と場所は架空のものです。
自分のゲームに入れる動画の権利は、作る方が確かめてください。
