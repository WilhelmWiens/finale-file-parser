"""The MusicXML sound (`<instrument-sound>`) of each General MIDI program.

Names are from MusicXML 4.0's `sounds.xml`. Given only for the programs of the sixteen melodic and
effect families that name an instrument (0 to 79): MuseScore 4.7.5 then takes the matching
instrument, where the bare program leads it to the first template that uses it (61 a natural horn,
44 a violone, 74 a wind group). From 80 on the sounds are synthetic or have no name of their own.
"""

from __future__ import annotations

__all__ = ["instrument_sound"]

_SOUNDS = tuple(
    """
    keyboard.piano.grand keyboard.piano.grand keyboard.piano.electric keyboard.piano.honky-tonk
    keyboard.piano.electric keyboard.piano.electric keyboard.harpsichord keyboard.clavichord
    keyboard.celesta pitched-percussion.glockenspiel pitched-percussion.music-box
    pitched-percussion.vibraphone pitched-percussion.marimba pitched-percussion.xylophone
    pitched-percussion.tubular-bells pitched-percussion.hammer-dulcimer
    keyboard.organ.drawbar keyboard.organ.percussive keyboard.organ.rotary keyboard.organ.pipe
    keyboard.organ.reed keyboard.accordion wind.reed.harmonica keyboard.bandoneon
    pluck.guitar.nylon-string pluck.guitar.steel-string pluck.guitar.electric pluck.guitar.electric
    pluck.guitar.electric pluck.guitar.electric pluck.guitar.electric pluck.guitar.electric
    pluck.bass.acoustic pluck.bass.electric pluck.bass.electric pluck.bass.fretless
    pluck.bass.electric pluck.bass.electric pluck.bass.synth pluck.bass.synth
    strings.violin strings.viola strings.cello strings.contrabass
    strings.group strings.group pluck.harp drum.timpani
    strings.group strings.group strings.group.synth strings.group.synth
    voice.aa voice.oo voice.synth effect.orchestra-hit
    brass.trumpet brass.trombone brass.tuba brass.trumpet
    brass.french-horn brass.group brass.group.synth brass.group.synth
    wind.reed.saxophone.soprano wind.reed.saxophone.alto wind.reed.saxophone.tenor
    wind.reed.saxophone.baritone wind.reed.oboe wind.reed.english-horn wind.reed.bassoon
    wind.reed.clarinet
    wind.flutes.flute.piccolo wind.flutes.flute wind.flutes.recorder wind.flutes.panpipes
    wind.flutes.blown-bottle wind.flutes.shakuhachi wind.flutes.whistle wind.flutes.ocarina
    """.split()
)


def instrument_sound(program: int) -> str | None:
    """The sound of a General MIDI program, counted from 0; None where there is no fitting one."""
    return _SOUNDS[program] if 0 <= program < len(_SOUNDS) else None
