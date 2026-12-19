"""Render the original CD promo sound design at 48 kHz."""
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io import wavfile

RATE = 48_000
DURATION = 29.52
TAU = 2 * np.pi
rng = np.random.default_rng(29152)
mix = np.zeros((round(DURATION * RATE), 2))
room = np.zeros_like(mix)


def timeline(seconds):
    return np.arange(round(seconds * RATE)) / RATE


def place(start, sound, level, pan=0, space=0.15):
    first = round(start * RATE)
    count = min(len(sound), len(mix) - first)
    angle = (pan + 1) * np.pi / 4
    stereo = sound[:count, None] * level * np.array([np.cos(angle), np.sin(angle)])
    mix[first:first + count] += stereo
    room[first:first + count] += stereo * space


def noise(t, low, high):
    band = signal.butter(2, [low, high], fs=RATE, btype="bandpass", output="sos")
    sound = signal.sosfilt(band, rng.standard_normal(len(t)))
    return sound / np.sqrt(np.mean(sound ** 2))


def edges(t, attack, release):
    return np.sin(np.pi / 2 * np.minimum(t / attack, 1)) ** 2 * (
        np.sin(np.pi / 2 * np.minimum((t[-1] - t) / release, 1)) ** 2
    )


def tone(start, seconds, hz, level, pan=0, swell=0.01):
    t = timeline(seconds)
    phase = TAU * hz * t
    sound = np.sin(phase + 0.18 * np.sin(2.01 * phase) * np.exp(-4 * t))
    sound += 0.13 * np.sin(3.003 * phase) * np.exp(-7 * t)
    envelope = edges(t, swell, min(0.4, seconds * 0.4))
    place(start, sound * envelope * np.exp(-2.4 * t / seconds), level, pan, 0.5)


def tap(start, hz, level, pan=0, softness=1):
    t = timeline(0.115)
    body = np.sin(TAU * (hz * t + 0.012 * (1 - np.exp(-130 * t))) )
    grain = noise(t, 750, 4800)
    sound = body * np.exp(-t * 60 / softness)
    sound += 0.43 * grain * np.exp(-t * 300 / softness)
    place(start, sound * edges(t, 0.001, 0.013), level, pan, 0.08)


def sweep(start, seconds, low, high, level, pan=0, descending=False):
    t = timeline(seconds)
    a, b = (high, low) if descending else (low, high)
    motion = signal.chirp(t, a, seconds, b, method="logarithmic", phi=-90)
    air = noise(t, 320, 3300)
    air *= 0.75 + 0.25 * np.sin(TAU * (9 * t + 7 * t * t))
    shape = edges(t, seconds * 0.62, seconds * 0.35)
    place(start, (0.56 * motion + 0.34 * air) * shape, level, pan, 0.26)


def paper(start, seconds, level, pan):
    t = timeline(seconds)
    sound = noise(t, 420, 5200) * (0.72 + 0.28 * np.sin(TAU * (13 * t + 30 * t * t)))
    place(start, sound * edges(t, seconds * 0.24, seconds * 0.73), level, pan, 0.13)


def pad(start, seconds, notes):
    t = timeline(seconds)
    for index, hz in enumerate(notes):
        for side in (-1, 1):
            phase = TAU * hz * (1 + side * 0.0018) * t + rng.uniform(0, TAU)
            sound = np.sin(phase + 0.18 * np.sin(TAU * 0.31 * t + index))
            sound += 0.19 * np.sin(phase * 2.001) + 0.075 * np.sin(phase * 3)
            shape = edges(t, min(1.8, seconds / 2), min(2.3, seconds / 2))
            shape *= 0.83 + 0.17 * np.sin(TAU * 0.21 * t + index)
            place(start, sound * shape, 0.020, side * (0.22 + index * 0.12), 0.26)


pad(0, 7.6, [110, 164.81, 261.63, 329.63])
pad(6.0, 6.9, [98, 146.83, 220, 293.66])
pad(11.9, 7.4, [82.41, 123.47, 196, 293.66])
pad(17.4, 8.4, [130.81, 196, 246.94, 329.63])
pad(23.8, 5.72, [110, 164.81, 220, 329.63])

# Warm thermal opening and understated text accents.
sweep(0, 1.95, 39, 78, 0.135, -0.2)
paper(0.09, 1.5, 0.023, 0.31)
tone(0.39, 2.25, 329.63, 0.049, 0.32, 0.36)
tone(1, 0.6, 523.25, 0.058, -0.17)
tap(1, 290, 0.105, -0.09)
for i in range(8):
    pan = -0.72 + i * 0.2
    tap(2.55 + i * 0.019, 310 + 49 * i, 0.055 + i * 0.003, pan, 0.43)
paper(2.53, 0.32, 0.065, 0.24)
for start, pans in ((3.25, [-0.23, -0.08, 0.19]), (4.2, [0.18, 0.05, -0.18])):
    for i, pan in enumerate(pans):
        tap(start + [0, 0.068, 0.149][i], 266 + 33 * i, 0.128 - 0.021 * i, pan)
tone(5.4, 1.15, 440, 0.086, -0.23, 0.045)
tone(5.49, 1.0, 659.25, 0.044, 0.33, 0.075)
sweep(5.18, 0.43, 120, 370, 0.083)

# Liquid photo zoom, then the heavier cut to the desktop.
sweep(6.13, 0.7, 95, 420, 0.19, -0.3)
for i, hz in enumerate([294, 410, 377, 538, 630]):
    sweep(6.29 + i * 0.047, 0.19, hz * 0.68, hz, 0.075, -0.56 + 0.27 * i)
tone(6.64, 1.48, 587.33, 0.046, 0.29, 0.11)
sweep(8.53, 0.79, 41, 142, 0.39, 0, descending=True)
paper(8.61, 0.44, 0.088, -0.38)
tap(8.91, 112, 0.17)
paper(10.27, 0.54, 0.093, -0.35)
paper(10.48, 0.24, 0.044, 0.28)
tap(10.68, 208, 0.12, 0.34)
tap(11.2, 350, 0.18, 0.2, 0.65)
for i, hz in enumerate([330, 370, 349, 415, 494]):
    start = 11.6 + 0.25 * i
    tap(start, hz, 0.149, -0.24 + 0.12 * i, 0.71)
    tone(start, 0.24, hz * 2, 0.026, -0.2 + 0.1 * i)
sweep(13.26, 0.63, 89, 318, 0.155, 0.17, descending=True)
paper(13.47, 0.3, 0.053, -0.14)
tap(14.5, 291, 0.2, -0.15, 0.79)

# A shortening tick interval gives the transfer a clear sense of momentum.
for i, fraction in enumerate(np.linspace(0, 1, 13)):
    start = 15 + 2.5 * (1 - (1 - fraction) ** 1.72)
    tap(start, 367 + i * 21, 0.094 + i * 0.003, (-1) ** i * 0.22, 0.59)
sweep(17.48, 0.56, 145, 482, 0.079)
for i, hz in enumerate([523.25, 659.25, 783.99, 1046.50]):
    tone(18 + i * 0.047, 1.45 - i * 0.12, hz, 0.106 - i * 0.017, -0.48 + 0.32 * i)

for i, start in enumerate([18.8, 19.48, 20.2, 20.96, 21.76, 22.55, 23.35]):
    pan = (-1) ** i * 0.51
    paper(start, 0.23 + i * 0.028, 0.074, pan)
    tap(start + 0.11, 250 + i * 15, 0.105, -pan * 0.55, 0.83)
    if i in (1, 3, 6):
        sweep(start + 0.1, 0.48, 102, 259 + i * 17, 0.116, -pan * 0.65)

sweep(24.22, 0.92, 63, 195, 0.164, 0.04, descending=True)
paper(24.35, 0.79, 0.105, -0.48)
paper(24.41, 0.72, 0.077, 0.53)
tap(25.4, 264, 0.105, -0.13)
tone(25.4, 0.79, 440, 0.051, 0.22)
sweep(27.08, 0.56, 75, 191, 0.096)
tap(27.4, 176, 0.15)
for offset, hz, pan, level in [
    (0, 220, 0, 0.123), (0, 440, -0.22, 0.078),
    (0.07, 659.25, 0.3, 0.091), (0.16, 880, -0.39, 0.061),
    (0.24, 1108.73, 0.47, 0.036),
]:
    tone(27.4 + offset, 1.92 - offset, hz, level, pan, 0.025)

# Dark stereo reflections keep the short foley close and the notes spacious.
room = signal.sosfilt(signal.butter(2, 3400, fs=RATE, output="sos"), room, axis=0)
for seconds, gain, cross in [
    (0.037, 0.24, True), (0.061, 0.19, False), (0.097, 0.15, True),
    (0.143, 0.12, False), (0.207, 0.08, True), (0.291, 0.05, False),
]:
    delay = round(seconds * RATE)
    mix[delay:] += room[:-delay, ::-1 if cross else 1] * gain

mix = signal.sosfilt(signal.butter(2, 30, fs=RATE, btype="highpass", output="sos"), mix, axis=0)
mix *= edges(timeline(DURATION), 0.018, 0.18)[:, None]
mix = np.tanh(mix * 2.45)
mix *= 10 ** (-2 / 20) / np.max(np.abs(mix))
pcm = np.round(mix * 32767).astype(np.int16)
wavfile.write(Path(__file__).with_suffix(".wav"), RATE, pcm)
