"""Синтезирует три коротких сигнала уведомлений (собственные, без чужих записей) в wfc/data/sounds/."""
import math
import os
import struct
import wave

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wfc", "data", "sounds")
RATE = 44100


def tone(freq, dur, vol=0.5, decay=5.0, harmonics=((1, 1.0), (2, 0.35), (3, 0.12))):
    n = int(RATE * dur)
    out = []
    for i in range(n):
        t = i / RATE
        env = math.exp(-decay * t) * min(1.0, i / (RATE * 0.004))  # мягкое начало без щелчка
        s = sum(a * math.sin(2 * math.pi * freq * h * t) for h, a in harmonics)
        out.append(vol * env * s / 1.5)
    return out


def mix(parts, total):
    buf = [0.0] * int(RATE * total)
    for start, samples in parts:
        o = int(RATE * start)
        for i, v in enumerate(samples):
            if o + i < len(buf):
                buf[o + i] += v
    return buf


def save(name, buf):
    peak = max(1e-9, max(abs(v) for v in buf))
    scale = min(1.0, 0.85 / peak)
    os.makedirs(OUT, exist_ok=True)
    with wave.open(os.path.join(OUT, name), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v * scale)) * 32767)) for v in buf))


if __name__ == "__main__":
    save("chime.wav", mix([(0, tone(880, 0.9, decay=4.5)), (0.14, tone(1318.5, 1.1, decay=4.0))], 1.3))
    save("soft.wav", mix([(0, tone(523.25, 0.7, vol=0.4, decay=7, harmonics=((1, 1), (2, 0.15))))], 0.7))
    save("alert.wav", mix([(k * 0.16, tone(f, 0.22, decay=9, harmonics=((1, 1), (3, 0.2))))
                           for k, f in enumerate((740, 880, 1109))], 0.8))
    print("готово:", OUT)
