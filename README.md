<p align="center">
  <img src="app/icon_1024.png" width="160" alt="OP-Z Backup icon">
</p>

<h1 align="center">OP-Z Backup</h1>

<p align="center">
  One click turns the pattern on your OP-Z into an Ableton Live set,<br>
  with separate stems, MIDI and the right tempo.
</p>

---

The OP-Z is a great scratchpad, but ideas tend to stay stuck on it. This little Mac app fixes that: when you've made something worth keeping, plug in, double-click, and a minute or two later it's sitting in Live ready to grow into a track.

## What you get

Every backup is a Live set containing:

- **A stem for each track** that makes sound: kick, snare, perc, sample, bass, lead, arp, chord
- **The MIDI notes** for each part, so you can swap in your own instruments
- **A reference mix** of the whole pattern (muted, just there to compare against)
- **The tempo**, read straight from the OP-Z

Backups all land in one Live project, each named with a random word and the date, like `tallow 2026-12-20`. You never have to think of a name or pick a folder.

## What you need

- A Mac
- Ableton Live 11
- An OP-Z and a USB-C cable that carries data (some only charge)
- Python 3.9 or newer (run `python3 --version` to check)

## Setting it up

Open Terminal and paste:

```sh
git clone https://github.com/erickfm/opz-backup.git
cd opz-backup
./install.sh
```

That's it. An **OP-Z Backup** app appears on your Desktop.

## Backing up an idea

1. Turn the OP-Z on as usual and plug it into your Mac.
2. Select the pattern you want to keep.
3. Double-click **OP-Z Backup** and choose how long the pattern is.
4. Hands off the OP-Z while it works. It plays the pattern nine times: once all together, then once per track.

When it's done, the new set opens in Live.

The first time, macOS asks whether OP-Z Backup can use the microphone. Say yes: that's how it records the OP-Z's audio over USB. Nothing is recorded from your actual mic.

## If something isn't working

| What you see | What to try |
| --- | --- |
| "OP-Z not found" | Check the cable carries data, and that the OP-Z was switched on normally. If you held a button while powering on, it's in disk mode: turn it off and on again. |
| "The OP-Z did not send MIDI clock" | On the OP-Z, hold **tempo + screen**. Keys 2, 3 and 5 should be lit (MIDI in, MIDI out, clock out). |
| Every stem sounds like the full mix | Hold **tempo + screen** and make sure key 1 is off. Tracks 1-8 should be on MIDI channels 1-8, which is the default. |
| The backup is silent | macOS blocked audio input. Allow OP-Z Backup under System Settings > Privacy & Security > Microphone. |
| The recording cuts off the pattern | Pick a longer length. The app offers 4, 8 or 16 bars. |

## Prefer the terminal?

The installer also gives you an `opz-backup` command:

```sh
opz-backup                 # 4 bars, random name
opz-backup "night idea"    # choose the name yourself
opz-backup --bars 8        # longer pattern
opz-backup --mix-only      # quick single pass: mix + MIDI, no stems
opz-backup --check         # can the Mac see the OP-Z?
opz-backup --help          # everything else
```

Backups go to `~/Documents/music/opz`. To use a different folder, set `OPZ_BACKUP_DIR`.

## Good to know

- **Stems won't add up to exactly the mix.** The OP-Z's master effects respond differently to one track than to all eight playing together.
- **This isn't a device backup.** It saves how your pattern sounds and what notes it plays. It doesn't copy the OP-Z project file, so it can't restore anything to the OP-Z.
- **Tested on Live 11.3 with one OP-Z.** If yours behaves differently, please open an issue and say what happened.

<details>
<summary>How it works, for the curious</summary>

- It sends MIDI Start and Stop to the OP-Z and counts its clock ticks, so each pass is exactly the number of bars you asked for at the OP-Z's own tempo.
- To isolate a track, it sends the OP-Z's mute message (CC 53) to the other seven and records the USB audio.
- A Live set is gzipped XML. The tool starts from Live's own empty default set and adds warped audio clips for the stems and MIDI clips for the notes.

</details>

---

MIT licensed. Not affiliated with teenage engineering or Ableton; just a fan of both.
