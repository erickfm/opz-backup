# opz-backup

Back up whatever pattern is selected on a teenage engineering OP-Z into an Ableton Live set, hands-off. Treat the OP-Z as a scratchpad: when an idea is worth keeping, one click turns it into a Live set with separate stems and MIDI, ready to develop.

Each backup gives you:

- a stereo reference mix (muted)
- one audio track per OP-Z track that makes sound (kick, snare, perc, sample, bass, lead, arp, chord)
- one MIDI track per part with the notes it played
- the set tempo, measured from the OP-Z's clock

All backups live in a single Live project, one set per idea, named with a random word and the date (`tallow 2026-12-20.als`).

## Requirements

- macOS
- Ableton Live 11 in `/Applications` (built and tested with Live 11.3 Suite)
- An OP-Z connected over USB-C with a data cable
- Python 3.9 or newer

## Install

```sh
git clone https://github.com/erickfm/opz-backup.git
cd opz-backup
./install.sh
```

This creates a private Python environment, links an `opz-backup` command into `~/.local/bin`, and builds an **OP-Z Backup** app on your Desktop.

## Use

1. Switch the OP-Z on normally (not disk mode) and plug it into the Mac.
2. Select the pattern you want to keep.
3. Double-click **OP-Z Backup**, pick the pattern length, and leave the OP-Z alone until it finishes.

The app plays the pattern nine times (once for the mix, once per track), then opens the new set in Live. The first run asks for microphone access; that is the USB audio recording.

From a terminal:

```sh
opz-backup                 # 4 bars, random name
opz-backup "night idea"    # your own name
opz-backup --bars 8        # longer pattern
opz-backup --mix-only      # one pass: mix + MIDI, no stems
opz-backup --check         # is the OP-Z visible?
opz-backup --help
```

Backups are written to `~/Documents/music/opz`. Set `OPZ_BACKUP_DIR` to use another folder.

## OP-Z settings

Hold **tempo + screen** to see the MIDI settings. Keys 2 (MIDI in), 3 (MIDI out) and 5 (clock out) should be lit. Key 1 (channel one to active) should be off, and tracks 1-8 should be on their default MIDI channels 1-8.

## How it works

- Sends MIDI Start/Stop to the OP-Z and counts its clock ticks, so every pass is exactly the requested number of bars at the OP-Z's own tempo.
- Solos each track by sending the OP-Z's mute CC (53) to the other seven, and records the OP-Z's USB audio.
- Builds the `.als` (gzipped XML) from Live's own empty default set, adding warped arrangement clips for each stem and MIDI clips for the notes.

## Limitations

- The OP-Z's master effects react to one track differently than to all eight, so stems do not sum exactly to the mix.
- This captures how the pattern sounds and its notes. It does not back up the OP-Z project file and cannot restore anything to the device.
- Only Live 11 has been tested. If the OP-Z does not respond to Start on its own tempo, `--bpm 120` makes the Mac drive the clock. If stems all contain the full mix, try `--solo-method audio`.

Not affiliated with teenage engineering or Ableton.
