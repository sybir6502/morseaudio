#!/usr/bin/env python3
"""
Generator plików audio do nauki alfabetu Morse'a.

Każda grupa liter (np. "A E T") trafia do osobnego pliku. Dla każdego znaku:
sygnał Morse'a -> przerwa -> głos mówiący, jaka to litera.
Znaki mogą być nadawane po kolei albo losowo wymieszane.

Wymagania:
    pip install numpy gTTS imageio-ffmpeg
    ffmpeg - systemowy (w PATH) albo z pip: pip install imageio-ffmpeg
    opcjonalnie espeak-ng - głos offline (--engine espeak)

Przykłady:
    python morse_audio.py "A E T"
    python morse_audio.py "A E T" --shuffle --repeat 3 --wpm 15 --pause 1.5 -o aet.mp3
    python morse_audio.py "A E T" "I M N" "S O K" --mode random -n 20 -o lekcja_{group}.mp3
"""

import argparse
import io
import random
import shutil
import subprocess
import sys
import wave

import numpy as np

SAMPLE_RATE = 44100

MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.",
    "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..",
    "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
    "Y": "-.--", "Z": "--..",
    # polskie znaki
    "Ą": ".-.-", "Ć": "-.-..", "Ę": "..-..", "Ł": ".-..-", "Ń": "--.--",
    "Ó": "---.", "Ś": "...-...", "Ź": "--..-.", "Ż": "--..-",
    # cyfry
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-",
    "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.",
    # wybrane znaki interpunkcyjne
    ".": ".-.-.-", ",": "--..--", "?": "..--..", "/": "-..-.", "=": "-...-",
}

# Jak wymawiać litery (gTTS czytając samo "B" bywa niewyraźne)
SPOKEN_PL = {
    "A": "a", "B": "be", "C": "ce", "D": "de", "E": "e", "F": "ef", "G": "gie",
    "H": "ha", "I": "i", "J": "jot", "K": "ka", "L": "el", "M": "em", "N": "en",
    "O": "o", "P": "pe", "Q": "ku", "R": "er", "S": "es", "T": "te", "U": "u",
    "V": "fau", "W": "wu", "X": "iks", "Y": "igrek", "Z": "zet",
    "Ą": "ą", "Ć": "cie", "Ę": "ę", "Ł": "eł", "Ń": "eń", "Ó": "o kreskowane",
    "Ś": "eś", "Ź": "ziet", "Ż": "żet",
    "0": "zero", "1": "jeden", "2": "dwa", "3": "trzy", "4": "cztery",
    "5": "pięć", "6": "sześć", "7": "siedem", "8": "osiem", "9": "dziewięć",
    ".": "kropka", ",": "przecinek", "?": "znak zapytania", "/": "ukośnik",
    "=": "znak równości",
}


def silence(seconds: float) -> np.ndarray:
    return np.zeros(int(SAMPLE_RATE * seconds), dtype=np.float32)


def tone(seconds: float, freq: float, volume: float) -> np.ndarray:
    n = int(SAMPLE_RATE * seconds)
    t = np.arange(n) / SAMPLE_RATE
    sig = np.sin(2 * np.pi * freq * t).astype(np.float32) * volume
    # łagodne narastanie/opadanie (5 ms), żeby nie było trzasków
    ramp = min(int(SAMPLE_RATE * 0.005), n // 2)
    if ramp > 0:
        env = np.linspace(0, 1, ramp, dtype=np.float32)
        sig[:ramp] *= env
        sig[-ramp:] *= env[::-1]
    return sig


def morse_letter(code: str, wpm: float, freq: float, volume: float) -> np.ndarray:
    """Jedna litera: kropka = 1 jednostka, kreska = 3, przerwa wewnątrz = 1."""
    unit = 1.2 / wpm  # standard PARIS
    parts = []
    for i, sym in enumerate(code):
        if i:
            parts.append(silence(unit))
        parts.append(tone(unit * (3 if sym == "-" else 1), freq, volume))
    return np.concatenate(parts)


def ffmpeg() -> str:
    """Ścieżka do ffmpeg: systemowy z PATH albo dostarczony przez pip (imageio-ffmpeg)."""
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        sys.exit("Nie znaleziono ffmpeg. Zainstaluj go poleceniem:\n"
                 "    pip install imageio-ffmpeg\n"
                 "albo systemowo, np.: sudo apt install ffmpeg")


def speak(text: str, lang: str, engine: str) -> np.ndarray:
    """Synteza mowy (gTTS online lub espeak-ng offline) -> mono float32."""
    if engine == "gtts":
        from gtts import gTTS

        buf = io.BytesIO()
        gTTS(text=text, lang=lang).write_to_fp(buf)
        raw = buf.getvalue()
    else:
        raw = subprocess.run(["espeak-ng", "-v", lang, "-s", "140", "--stdout", text],
                             capture_output=True, check=True).stdout
    pcm = subprocess.run(
        [ffmpeg(), "-loglevel", "error", "-i", "pipe:0",
         "-f", "s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "pipe:1"],
        input=raw, capture_output=True, check=True,
    ).stdout
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768


def save(audio: np.ndarray, path: str) -> None:
    data = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()
    if path.lower().endswith(".wav"):
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SAMPLE_RATE)
            w.writeframes(data)
    else:  # mp3 / ogg / itp. przez ffmpeg
        subprocess.run(
            [ffmpeg(), "-y", "-loglevel", "error", "-f", "s16le", "-ac", "1",
             "-ar", str(SAMPLE_RATE), "-i", "pipe:0", path],
            input=data, check=True,
        )


def parse_group(text: str) -> list[str]:
    """'A E T', 'AET' albo 'A,E,T' -> ['A', 'E', 'T'] (bez duplikatów)."""
    chars = []
    for c in text.upper():
        if c.isspace() or c in ",;":
            continue
        if c not in MORSE:
            sys.exit(f"Nieznany znak '{c}' w grupie '{text}'")
        if c not in chars:
            chars.append(c)
    if not chars:
        sys.exit(f"Pusta grupa: '{text}'")
    return chars


def build_sequence(group: list[str], repeat: int, mode: str, count: int | None,
                   rng: random.Random) -> list[str]:
    """
    mode:
      order   - znaki po kolei, każdy powtórzony `repeat` razy pod rząd (A A E E T T)
      cycle   - cała grupa po kolei, `repeat` razy (A E T A E T)
      shuffle - każdy znak `repeat` razy, wszystko losowo wymieszane
      random  - `count` losowań z grupy (domyślnie len(grupa) * repeat)
    W trybach losowych ten sam znak nie występuje dwa razy pod rząd (o ile się da).
    """
    if mode == "order":
        return [c for c in group for _ in range(repeat)]
    if mode == "cycle":
        return group * repeat
    if mode == "shuffle":
        seq = [c for c in group for _ in range(repeat)]
        best = seq[:]
        for _ in range(200):  # spróbuj uniknąć powtórek obok siebie
            rng.shuffle(seq)
            if len(group) == 1 or all(a != b for a, b in zip(seq, seq[1:])):
                return seq
            best = seq[:]
        return best
    # random
    n = count or len(group) * repeat
    seq: list[str] = []
    for _ in range(n):
        choices = [c for c in group if not seq or c != seq[-1]] or group
        seq.append(rng.choice(choices))
    return seq


def output_name(template: str, group: list[str], many: bool) -> str:
    if "{group}" in template:
        return template.replace("{group}", "".join(group))
    if many:  # kilka grup -> dopisz nazwę grupy przed rozszerzeniem
        base, dot, ext = template.rpartition(".")
        return f"{base}_{''.join(group)}.{ext}" if dot else f"{template}_{''.join(group)}"
    return template


def main() -> None:
    p = argparse.ArgumentParser(
        description="Morse + głos: generator audio do nauki, oparty o grupy liter.",
        epilog='Przykład: python morse_audio.py "A E T" "I M N" --mode shuffle -r 3 -o lekcja.mp3 '
               "(powstaną lekcja_AET.mp3 i lekcja_IMN.mp3)",
    )
    p.add_argument("groups", nargs="+",
                   help="grupy liter, każda grupa = osobny plik, np. \"A E T\" \"I M N\"")
    p.add_argument("-o", "--output", default="morse.mp3",
                   help="plik wyjściowy (.wav, .mp3, ...); przy kilku grupach dopisywana jest "
                        "nazwa grupy, można też użyć {group}, np. lekcja_{group}.mp3")
    p.add_argument("-r", "--repeat", type=int, default=1, help="ile razy powtórzyć każdy znak (domyślnie 1)")
    p.add_argument("-m", "--mode", choices=["order", "cycle", "shuffle", "random"], default="order",
                   help="kolejność: order = A A E E T T, cycle = A E T A E T, "
                        "shuffle = losowo wymieszane (każdy znak tyle samo razy), "
                        "random = losowanie z grupy (domyślnie order)")
    p.add_argument("--shuffle", action="store_const", const="shuffle", dest="mode",
                   help="skrót dla --mode shuffle")
    p.add_argument("-n", "--count", type=int,
                   help="liczba znaków w trybie random (domyślnie rozmiar grupy * repeat)")
    p.add_argument("--seed", type=int, help="ziarno losowania (ta sama kolejność przy kolejnym uruchomieniu)")
    p.add_argument("-w", "--wpm", type=float, default=20, help="prędkość nadawania w słowach/min (domyślnie 20)")
    p.add_argument("-p", "--pause", type=float, default=1.0,
                   help="przerwa [s] między Morsem a głosem (domyślnie 1.0)")
    p.add_argument("-g", "--gap", type=float, default=1.5,
                   help="przerwa [s] po głosie, przed kolejnym znakiem (domyślnie 1.5)")
    p.add_argument("--freq", type=float, default=700, help="częstotliwość tonu w Hz (domyślnie 700)")
    p.add_argument("--volume", type=float, default=0.6, help="głośność tonu 0..1 (domyślnie 0.6)")
    p.add_argument("--lang", default="pl", help="język głosu (domyślnie pl)")
    p.add_argument("--engine", choices=["gtts", "espeak"], default="gtts",
                   help="silnik mowy: gtts (Google, online, ładny głos) lub espeak (offline)")
    p.add_argument("--no-voice", action="store_true", help="tylko Morse, bez głosu")
    args = p.parse_args()

    rng = random.Random(args.seed)
    groups = [parse_group(g) for g in args.groups]
    voice_cache: dict[str, np.ndarray] = {}

    for group in groups:
        sequence = build_sequence(group, args.repeat, args.mode, args.count, rng)
        print(f"Grupa {' '.join(group)}: {' '.join(sequence)}")

        parts = [silence(0.5)]
        for c in sequence:
            parts.append(morse_letter(MORSE[c], args.wpm, args.freq, args.volume))
            if not args.no_voice:
                if c not in voice_cache:
                    voice_cache[c] = speak(SPOKEN_PL.get(c, c) if args.lang == "pl" else c,
                                           args.lang, args.engine)
                parts.append(silence(args.pause))
                parts.append(voice_cache[c])
            parts.append(silence(args.gap))

        audio = np.concatenate(parts)
        out = output_name(args.output, group, len(groups) > 1)
        save(audio, out)
        print(f"  -> zapisano {out} ({len(audio) / SAMPLE_RATE:.1f} s)")


if __name__ == "__main__":
    main()
