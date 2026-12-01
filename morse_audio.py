#!/usr/bin/env python3
"""
Generator plików audio do nauki alfabetu Morse'a.

Dla każdej litery: sygnał Morse'a -> przerwa -> głos mówiący, jaka to litera.
Całość powtarzana zadaną liczbę razy.

Wymagania:
    pip install numpy gTTS
    ffmpeg (w PATH) - do dekodowania głosu i ewentualnego zapisu MP3
    opcjonalnie espeak-ng - głos offline (--engine espeak)

Przykłady:
    python morse_audio.py ABC
    python morse_audio.py SOS --wpm 15 --repeat 3 --pause 1.5 -o sos.mp3
    python morse_audio.py ABCDEFGHIJKLMNOPQRSTUVWXYZ --farnsworth 8 --wpm 20
"""

import argparse
import io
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
        ["ffmpeg", "-loglevel", "error", "-i", "pipe:0",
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
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ac", "1",
             "-ar", str(SAMPLE_RATE), "-i", "pipe:0", path],
            input=data, check=True,
        )


def main() -> None:
    p = argparse.ArgumentParser(description="Morse + głos: generator audio do nauki.")
    p.add_argument("letters", help="znaki do nadania, np. ABC lub 'SOS'")
    p.add_argument("-o", "--output", default="morse.wav", help="plik wyjściowy (.wav, .mp3, ...)")
    p.add_argument("-r", "--repeat", type=int, default=1, help="ile razy powtórzyć każdy znak (domyślnie 1)")
    p.add_argument("-w", "--wpm", type=float, default=20, help="prędkość nadawania w słowach/min (domyślnie 20)")
    p.add_argument("-p", "--pause", type=float, default=1.0,
                   help="przerwa [s] między Morsem a głosem (domyślnie 1.0)")
    p.add_argument("-g", "--gap", type=float, default=1.5,
                   help="przerwa [s] po głosie, przed kolejnym znakiem (domyślnie 1.5)")
    p.add_argument("--freq", type=float, default=700, help="częstotliwość tonu w Hz (domyślnie 700)")
    p.add_argument("--volume", type=float, default=0.6, help="głośność tonu 0..1 (domyślnie 0.6)")
    p.add_argument("--lang", default="pl", help="język głosu gTTS (domyślnie pl)")
    p.add_argument("--engine", choices=["gtts", "espeak"], default="gtts",
                   help="silnik mowy: gtts (Google, online, ładny głos) lub espeak (offline)")
    p.add_argument("--no-voice", action="store_true", help="tylko Morse, bez głosu")
    p.add_argument("--shuffle", action="store_true", help="losowa kolejność znaków")
    args = p.parse_args()

    chars = [c for c in args.letters.upper() if not c.isspace()]
    unknown = [c for c in chars if c not in MORSE]
    if unknown:
        sys.exit(f"Nieznane znaki: {''.join(unknown)}")

    sequence = [c for c in chars for _ in range(args.repeat)]
    if args.shuffle:
        np.random.shuffle(sequence)

    voice_cache: dict[str, np.ndarray] = {}
    parts = [silence(0.5)]
    for c in sequence:
        print(f"{c}  {MORSE[c]}")
        parts.append(morse_letter(MORSE[c], args.wpm, args.freq, args.volume))
        if not args.no_voice:
            if c not in voice_cache:
                voice_cache[c] = speak(SPOKEN_PL.get(c, c) if args.lang == "pl" else c,
                                       args.lang, args.engine)
            parts.append(silence(args.pause))
            parts.append(voice_cache[c])
        parts.append(silence(args.gap))

    audio = np.concatenate(parts)
    save(audio, args.output)
    print(f"Zapisano {args.output} ({len(audio) / SAMPLE_RATE:.1f} s)")


if __name__ == "__main__":
    main()
