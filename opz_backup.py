#!/usr/bin/env python3
"""Back up the pattern currently selected on an OP-Z into an Ableton Live set.

Plays the pattern once for the full mix (recording MIDI notes at the same
time), then once per track with every other track muted, and writes a Live
project with one audio track per stem and one MIDI track per part.
"""
import argparse
import datetime
import os
import random
import signal
import subprocess
import sys
import threading
import time

import numpy as np
import soundfile as sf

from als import LiveSet, live_app_path

TRACKS = ["kick", "snare", "perc", "sample", "bass", "lead", "arp", "chord"]
DRUMS = {"kick", "snare", "perc", "sample"}
COLORS = {"mix": 13, "kick": 14, "snare": 2, "perc": 4, "sample": 18,
          "bass": 9, "lead": 25, "arp": 22, "chord": 20}
CC_MUTE = {"mute": 53, "audio": 54}
# every backup goes into this one Live project folder
OUT_ROOT = os.path.expanduser(os.environ.get("OPZ_BACKUP_DIR", "~/Documents/music/opz"))
WORDS = """amber anvil aspen atlas badger basil birch bramble brass cactus candle canyon cedar
cinder clover cobalt comet copper coral cricket crow dagger delta dune ember fable falcon fennel
fern ferry flint fog fox garnet ginger glacier gravel harbor hazel heron hollow honey indigo iris
ivory jackal jade juniper kelp kettle lantern larch lemon linen lotus lunar maple marble marrow
meadow mesa mint mirror moss moth nectar nickel nimbus oak ochre olive onyx orbit orchid otter
paper pebble pepper pine plum pollen prism quartz quill raven reef river rust saffron sage salt
satin shale silk slate smoke sparrow spruce static stone sumac tallow thistle thunder tide timber
topaz tundra umber velvet violet walnut willow wren yarrow zinc""".split()
SILENCE = 10 ** (-60 / 20)  # peak below -60 dBFS counts as an empty track


class Session:
    def __init__(self, sr, bpm, beats):
        self.sr, self.bpm, self.beats = sr, bpm, beats
        self.mix = None      # ndarray (frames, 2)
        self.stems = {}      # name -> ndarray
        self.notes = {}      # name -> [(start_beats, dur_beats, pitch, vel)]


# ---------------------------------------------------------------- capture
def find_devices():
    import mido
    import sounddevice as sd
    ins = [n for n in mido.get_input_names() if "OP-Z" in n.upper()]
    outs = [n for n in mido.get_output_names() if "OP-Z" in n.upper()]
    audio = [i for i, d in enumerate(sd.query_devices())
             if "OP-Z" in d["name"].upper() and d["max_input_channels"] >= 2]
    return ins, outs, audio


def capture(bars, tracks, solo_method, bpm_external, tail, offset_ms):
    import mido
    import sounddevice as sd

    ins, outs, audio = find_devices()
    if not (ins and outs and audio):
        sys.exit("OP-Z not found over USB (MIDI in: %s, MIDI out: %s, audio: %s).\n"
                 "Plug it into the Mac with a data-capable USB-C cable and switch it on "
                 "normally (not in disk mode)." % (bool(ins), bool(outs), bool(audio)))
    sr = int(sd.query_devices(audio[0])["default_samplerate"])
    beats = bars * 4
    ticks_needed = beats * 24

    blocks, first_adc = [], []
    def on_audio(indata, frames, t, status):
        if not first_adc:
            first_adc.append(t.inputBufferAdcTime)
        blocks.append(indata.copy())
    stream = sd.InputStream(device=audio[0], channels=2, samplerate=sr,
                            dtype="float32", callback=on_audio)

    lock = threading.Lock()
    state = {"ticks": [], "notes": [], "armed": False, "stray": 0}
    def on_midi(msg):
        now = stream.time
        with lock:
            if msg.type == "clock":
                if state["armed"]:
                    state["ticks"].append(now)
                else:
                    state["stray"] += 1
            elif msg.type in ("note_on", "note_off") and state["armed"]:
                state["notes"].append((now, msg))

    stream.start()
    out = mido.open_output(outs[0])
    inp = mido.open_input(ins[0], callback=on_midi)

    def set_mutes(solo):
        for ch in range(len(TRACKS)):
            muted = solo is not None and ch != solo
            out.send(mido.Message("control_change", channel=ch,
                                  control=CC_MUTE[solo_method], value=1 if muted else 0))

    def play_pass(label, solo):
        """Returns (t_start, t_end, notes) in audio-stream time."""
        set_mutes(solo)
        time.sleep(0.2)
        with lock:
            state["ticks"], state["notes"], state["armed"] = [], [], True
            clock_was_running = state["stray"] > 0
            state["stray"] = 0
        t_send = stream.time
        out.send(mido.Message("start"))
        if bpm_external:
            # we are the clock: the OP-Z follows us
            period = 60.0 / bpm_external / 24
            t0 = time.perf_counter()
            for i in range(ticks_needed):
                while time.perf_counter() < t0 + i * period:
                    time.sleep(0.0002)
                out.send(mido.Message("clock"))
            t_start, t_end = t_send, t_send + ticks_needed * period
        else:
            deadline = time.time() + 3
            while not state["ticks"] and time.time() < deadline:
                time.sleep(0.005)
            if not state["ticks"]:
                out.send(mido.Message("stop"))
                raise RuntimeError(
                    "The OP-Z did not send MIDI clock after Start. Either enable MIDI in and "
                    "clock out on the OP-Z (hold tempo + screen, keys 2, 3 and 5 should be lit), "
                    "or rerun with --bpm <tempo> so the Mac drives the clock.")
            deadline = time.time() + beats * 60 / 30 + 5  # slowest tempo we wait for
            while len(state["ticks"]) <= ticks_needed and time.time() < deadline:
                time.sleep(0.002)
            if len(state["ticks"]) <= ticks_needed:
                out.send(mido.Message("stop"))
                raise RuntimeError("MIDI clock from the OP-Z stopped partway through '%s'." % label)
            t_start = t_send if clock_was_running else state["ticks"][0]
            t_end = t_start + (state["ticks"][ticks_needed] - state["ticks"][0])
        out.send(mido.Message("stop"))
        with lock:
            state["armed"] = False
            notes = list(state["notes"])
        time.sleep(tail)
        return t_start, t_end, notes

    passes = []
    try:
        out.send(mido.Message("stop"))
        time.sleep(0.5)
        plan = [("mix", None)] + [(TRACKS[i], i) for i in tracks]
        for n, (label, solo) in enumerate(plan, 1):
            print("  [%d/%d] %s" % (n, len(plan), label), flush=True)
            passes.append((label,) + play_pass(label, solo))
    finally:
        try:
            out.send(mido.Message("stop"))
            set_mutes(None)
        except Exception:
            pass
        time.sleep(0.2)
        stream.stop(); stream.close(); inp.close(); out.close()

    audio_all = np.concatenate(blocks)
    def cut(t_start, length_s):
        a = int(round((t_start - first_adc[0] + offset_ms / 1000) * sr))
        a = max(a, 0)
        return audio_all[a:a + int(round(length_s * sr))]

    _, t0, t1, raw_notes = passes[0]
    spb = (t1 - t0) / beats
    s = Session(sr, 60.0 / spb, beats)
    s.mix = cut(t0, t1 - t0 + tail)
    for label, ts, te, _ in passes[1:]:
        s.stems[label] = cut(ts, t1 - t0 + tail)

    held = {}
    for t, msg in raw_notes:
        if msg.channel >= len(TRACKS):
            continue
        name, pos = TRACKS[msg.channel], min(max((t - t0) / spb, 0.0), beats)
        key = (msg.channel, msg.note)
        if msg.type == "note_on" and msg.velocity > 0:
            held[key] = (pos, msg.velocity)
        elif key in held:
            start, vel = held.pop(key)
            s.notes.setdefault(name, []).append((start, max(pos - start, 0.05), msg.note, vel))
    for (ch, note), (start, vel) in held.items():
        s.notes.setdefault(TRACKS[ch], []).append((start, max(beats - start, 0.05), note, vel))
    return s


def demo_session():
    """Synthetic data, for testing the Live set without an OP-Z attached."""
    sr, bpm, beats = 48000, 112.0, 16
    s = Session(sr, bpm, beats)
    n = int(beats * 60 / bpm * sr) + 2 * sr
    t = np.arange(n) / sr
    spb = 60 / bpm
    def blips(freq, every, length):
        env = ((t % (every * spb)) < length * spb) & (t < beats * spb)
        mono = 0.3 * np.sin(2 * np.pi * freq * t) * env
        return np.stack([mono, mono], axis=1).astype("float32")
    s.stems = {"kick": blips(60, 1, 0.2), "snare": blips(220, 2, 0.1),
               "bass": blips(110, 0.5, 0.25), "lead": blips(660, 4, 2),
               "perc": np.zeros((n, 2), "float32")}
    s.mix = sum(s.stems.values())
    s.notes = {"kick": [(b, 0.25, 36, 100) for b in range(16)],
               "bass": [(b / 2, 0.25, 45 + (b % 3), 90) for b in range(32)],
               "lead": [(b, 2, 76, 110) for b in range(0, 16, 4)]}
    return s


# ---------------------------------------------------------------- output
def rms_db(x):
    return 20 * np.log10(max(float(np.sqrt(np.mean(np.square(x)))), 1e-9))


def write_project(s, name):
    # one Live project ("opz") holds every backup: a set per idea, samples in a folder per set
    proj = OUT_ROOT
    today = datetime.date.today().isoformat()
    for _ in range(200):
        title = "%s %s" % (name or random.choice(WORDS), today)
        if not os.path.exists(os.path.join(proj, title + ".als")):
            break
        if name:  # same name twice in one day: add the time
            title += datetime.datetime.now().strftime(" %H%M%S")
            break
    rel = os.path.join("Samples", "Imported", title)
    os.makedirs(os.path.join(proj, rel))
    os.makedirs(os.path.join(proj, "MIDI"), exist_ok=True)
    # Live only resolves project-relative sample paths inside a recognised project folder
    os.makedirs(os.path.join(proj, "Ableton Project Info"), exist_ok=True)

    live = LiveSet()
    # the OP-Z runs at whole-number tempos; clips are warped, so snapping is lossless
    bpm_set = round(s.bpm) if abs(s.bpm - round(s.bpm)) < 0.3 else round(s.bpm, 2)
    live.set_tempo(bpm_set)

    def audio(label, data, muted=False):
        fn = "%s.wav" % label
        path = os.path.join(proj, rel, fn)
        sf.write(path, data, s.sr, subtype="PCM_24")
        live.add_audio(label, path, os.path.join(rel, fn), len(data), s.sr, s.bpm, s.beats,
                       color=COLORS.get(label.split()[-1], 10), muted=muted,
                       warp_mode=0 if label in DRUMS else 4)

    audio("OP-Z mix", s.mix, muted=True)
    kept, empty = [], []
    for label in TRACKS:
        if label not in s.stems:
            continue
        if np.max(np.abs(s.stems[label]), initial=0) < SILENCE:
            empty.append(label)
            continue
        audio(label, s.stems[label])
        kept.append(label)
    for label in TRACKS:
        if s.notes.get(label):
            live.add_midi(label + " midi", s.notes[label], s.beats, color=COLORS[label])

    if s.notes:
        import mido
        mid = mido.MidiFile(type=1, ticks_per_beat=480)
        tr = mido.MidiTrack(); mid.tracks.append(tr)
        tr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm_set)))
        for label in TRACKS:
            if not s.notes.get(label):
                continue
            ev = []
            for start, dur, pitch, vel in s.notes[label]:
                ev.append((int(round(start * 480)), 1, mido.Message("note_on", note=pitch, velocity=vel)))
                ev.append((int(round((start + dur) * 480)), 0, mido.Message("note_off", note=pitch)))
            ev.sort(key=lambda e: (e[0], e[1]))
            tr = mido.MidiTrack(); mid.tracks.append(tr)
            tr.append(mido.MetaMessage("track_name", name=label))
            last = 0
            for tick, _, msg in ev:
                tr.append(msg.copy(time=tick - last)); last = tick
        mid.save(os.path.join(proj, "MIDI", title + ".mid"))

    als_path = os.path.join(proj, title + ".als")
    live.write(als_path)

    print("\n%s" % als_path)
    print("  tempo %.2f BPM (set to %s), %d bars" % (s.bpm, bpm_set, s.beats // 4))
    print("  stems: %s" % (", ".join(kept) or "none"))
    if empty:
        print("  empty (skipped): %s" % ", ".join(empty))
    print("  midi: %s" % (", ".join(k for k in TRACKS if s.notes.get(k)) or "none"))
    if len(kept) >= 2:
        mix = rms_db(s.mix)
        if all(abs(rms_db(s.stems[k]) - mix) < 0.5 for k in kept):
            print("\n  WARNING: every stem is as loud as the full mix, so muting over MIDI did not\n"
                  "  take effect. Check MIDI in is enabled on the OP-Z, or try --solo-method audio.")
    return als_path


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("name", nargs="?", default="", help="name for this idea (default: a random word)")
    p.add_argument("--bars", type=int, default=4, help="bars to record per pass (default 4)")
    p.add_argument("--tracks", default=",".join(TRACKS),
                   help="comma-separated tracks to solo (default: all eight)")
    p.add_argument("--mix-only", action="store_true", help="one pass: stereo mix + MIDI, no stems")
    p.add_argument("--solo-method", choices=list(CC_MUTE), default="mute",
                   help="which OP-Z mute CC to use for soloing (default: mute)")
    p.add_argument("--bpm", type=float, help="drive the OP-Z from the Mac's clock at this tempo "
                   "instead of following the OP-Z's own tempo")
    p.add_argument("--tail", type=float, default=2.0, help="seconds of decay kept after each pass")
    p.add_argument("--offset-ms", type=float, default=0.0,
                   help="shift audio earlier (+) or later (-) against the grid")
    p.add_argument("--no-open", action="store_true", help="do not open the set in Live")
    p.add_argument("--demo", action="store_true", help="build a set from synthetic audio (no OP-Z)")
    p.add_argument("--check", action="store_true", help="only report whether the OP-Z is visible")
    a = p.parse_args()
    # a polite kill (e.g. Stop in the desktop app) still stops and unmutes the OP-Z
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))

    if a.check:
        ins, outs, audio = find_devices()
        print("MIDI in: %s\nMIDI out: %s\naudio input: %s" % (ins or "-", outs or "-", bool(audio)))
        sys.exit(0 if ins and outs and audio else 1)

    if a.demo:
        s = demo_session()
    else:
        tracks = [] if a.mix_only else [TRACKS.index(t.strip()) for t in a.tracks.split(",")]
        n = len(tracks) + 1
        print("Recording %d bars x %d passes from the OP-Z. Leave it alone until this finishes." % (a.bars, n))
        try:
            s = capture(a.bars, tracks, a.solo_method, a.bpm, a.tail, a.offset_ms)
        except RuntimeError as e:
            sys.exit("\n%s" % e)
    if not a.demo and not np.any(s.mix):
        sys.exit("\nThe recording is pure digital silence, which means macOS blocked audio input.\n"
                 "Allow the app that launched this (e.g. Terminal) under System Settings >\n"
                 "Privacy & Security > Microphone, then run it again. Nothing was saved.")
    als_path = write_project(s, a.name)
    if not a.no_open:
        subprocess.run(["open", "-a", live_app_path(), als_path])


if __name__ == "__main__":
    main()
