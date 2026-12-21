"""Build an Ableton Live 11 set (.als) from recorded stems and MIDI notes.

A .als file is gzipped XML. We start from Live's own empty default set, clone
its empty audio/MIDI tracks, and drop arrangement clips into them.
"""
import copy
import glob
import gzip
import os
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "templates")


def live_app_path():
    """The newest installed Live 11 (the set format here is Live 11's)."""
    apps = sorted(glob.glob("/Applications/Ableton Live 11*.app"))
    if not apps:
        raise SystemExit("Ableton Live 11 was not found in /Applications.")
    return apps[-1]


def default_set_path():
    # Live's own empty default set is the skeleton every backup is built on
    return os.path.join(live_app_path(), "Contents", "App-Resources", "Builtin",
                        "Templates", "DefaultLiveSet.als")


def _is_global_id(tag):
    # Elements whose Id must be unique across the whole set.
    return tag.endswith("Target") or tag == "Pointee" or tag.startswith("ControllerTargets.")


def _set(el, path, value):
    node = el.find(path)
    if node is None:
        raise KeyError(path)
    node.set("Value", str(value))


def _num(x):
    return repr(float(x)) if x != int(x) else str(int(x))


class LiveSet:
    def __init__(self):
        with gzip.open(default_set_path()) as f:
            self.root = ET.fromstring(f.read())
        self.ls = self.root.find("LiveSet")
        self.tracks = self.ls.find("Tracks")
        self.audio_proto = copy.deepcopy(self.tracks.find("AudioTrack"))
        self.midi_proto = copy.deepcopy(self.tracks.find("MidiTrack"))
        for t in list(self.tracks):
            if t.tag in ("AudioTrack", "MidiTrack"):
                self.tracks.remove(t)
        self.next_id = int(self.ls.find("NextPointeeId").get("Value"))
        self.next_track_id = 100
        self.next_clip_id = 0
        self.audio_clip = ET.parse(os.path.join(TEMPLATES, "audio_clip.xml")).getroot()
        self.midi_clip = ET.parse(os.path.join(TEMPLATES, "midi_clip.xml")).getroot()

    # -- tracks ---------------------------------------------------------
    def _add_track(self, proto, name, color, muted=False):
        t = copy.deepcopy(proto)
        t.set("Id", str(self.next_track_id))
        self.next_track_id += 1
        remap = {}
        for el in t.iter():
            if "Id" in el.attrib and _is_global_id(el.tag):
                remap[el.get("Id")] = str(self.next_id)
                el.set("Id", str(self.next_id))
                self.next_id += 1
        for el in t.iter("PointeeId"):
            if el.get("Value") in remap:
                el.set("Value", remap[el.get("Value")])
        _set(t, "Name/EffectiveName", name)
        _set(t, "Name/UserName", name)
        _set(t, "Color", color)
        if muted:
            _set(t, "DeviceChain/Mixer/Speaker/Manual", "false")
        # keep returns (and anything else) after the regular tracks
        idx = sum(1 for x in self.tracks if x.tag in ("AudioTrack", "MidiTrack"))
        self.tracks.insert(idx, t)
        return t

    def _clip_common(self, clip, name, color, beats):
        clip.set("Id", str(self.next_clip_id))
        self.next_clip_id += 1
        clip.set("Time", "0")
        b = _num(beats)
        _set(clip, "CurrentStart", 0)
        _set(clip, "CurrentEnd", b)
        _set(clip, "Loop/LoopStart", 0)
        _set(clip, "Loop/LoopEnd", b)
        _set(clip, "Loop/StartRelative", 0)
        _set(clip, "Loop/LoopOn", "true")
        _set(clip, "Loop/OutMarker", b)
        _set(clip, "Loop/HiddenLoopStart", 0)
        _set(clip, "Loop/HiddenLoopEnd", b)
        _set(clip, "Name", name)
        _set(clip, "Color", color)
        _set(clip, "ScrollerTimePreserver/LeftTime", 0)
        _set(clip, "ScrollerTimePreserver/RightTime", b)

    def add_audio(self, name, wav_path, rel_path, frames, sr, bpm, beats,
                  color=10, muted=False, warp_mode=4):
        """Audio track with one arrangement clip at bar 1, `beats` long.

        bpm is the tempo the audio was actually recorded at; the clip is
        warped so it follows the set tempo.
        """
        t = self._add_track(self.audio_proto, name, color, muted)
        clip = copy.deepcopy(self.audio_clip)
        self._clip_common(clip, name, color, beats)
        st = os.stat(wav_path)
        _set(clip, "SampleRef/FileRef/RelativePathType", 3)  # relative to project
        _set(clip, "SampleRef/FileRef/RelativePath", rel_path)
        _set(clip, "SampleRef/FileRef/Path", os.path.abspath(wav_path))
        _set(clip, "SampleRef/FileRef/OriginalFileSize", st.st_size)
        _set(clip, "SampleRef/FileRef/OriginalCrc", 0)
        _set(clip, "SampleRef/LastModDate", int(st.st_mtime))
        _set(clip, "SampleRef/DefaultDuration", frames)
        _set(clip, "SampleRef/DefaultSampleRate", sr)
        _set(clip, "IsWarped", "true")
        _set(clip, "WarpMode", warp_mode)
        wm = clip.find("WarpMarkers")
        for x in list(wm):
            wm.remove(x)
        spb = 60.0 / bpm
        ET.SubElement(wm, "WarpMarker", Id="0", SecTime="0", BeatTime="0")
        ET.SubElement(wm, "WarpMarker", Id="1", SecTime=repr(spb / 32), BeatTime="0.03125")
        t.find("DeviceChain/MainSequencer/Sample/ArrangerAutomation/Events").append(clip)
        return t

    def add_midi(self, name, notes, beats, color=20):
        """MIDI track with one arrangement clip. notes: (start, dur, pitch, vel) in beats."""
        t = self._add_track(self.midi_proto, name, color)
        clip = copy.deepcopy(self.midi_clip)
        self._clip_common(clip, name, color, beats)
        kt = clip.find("Notes/KeyTracks")
        for x in list(kt):
            kt.remove(x)
        by_pitch = {}
        for n in notes:
            by_pitch.setdefault(int(n[2]), []).append(n)
        note_id = 1
        for i, pitch in enumerate(sorted(by_pitch)):
            k = ET.SubElement(kt, "KeyTrack", Id=str(i))
            ns = ET.SubElement(k, "Notes")
            for start, dur, _, vel in sorted(by_pitch[pitch]):
                ET.SubElement(ns, "MidiNoteEvent", Time=repr(float(start)),
                              Duration=repr(float(dur)), Velocity=str(int(vel)),
                              VelocityDeviation="0", OffVelocity="64", Probability="1",
                              IsEnabled="true", NoteId=str(note_id))
                note_id += 1
            ET.SubElement(k, "MidiKey", Value=str(pitch))
        _set(clip, "Notes/NoteIdGenerator/NextId", note_id)
        t.find("DeviceChain/MainSequencer/ClipTimeable/ArrangerAutomation/Events").append(clip)
        return t

    # -- set-wide -------------------------------------------------------
    def set_tempo(self, bpm):
        master = self.ls.find("MasterTrack")
        tempo = master.find("DeviceChain/Mixer/Tempo")
        _set(tempo, "Manual", _num(bpm))
        target = tempo.find("AutomationTarget").get("Id")
        for env in master.iter("AutomationEnvelope"):
            pid = env.find("EnvelopeTarget/PointeeId")
            if pid is not None and pid.get("Value") == target:
                for ev in env.iter("FloatEvent"):
                    ev.set("Value", _num(bpm))

    def write(self, path):
        _set(self.ls, "NextPointeeId", self.next_id + 1)
        xml = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(self.root, encoding="utf-8")
        with gzip.open(path, "wb") as f:
            f.write(xml)
