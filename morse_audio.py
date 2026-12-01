#!/usr/bin/env python3
"""
Generator plików audio do nauki alfabetu Morse'a.

Każda grupa liter (np. "A E T") trafia do osobnego pliku. Dla każdego znaku:
sygnał Morse'a -> przerwa -> głos mówiący, jaka to litera.
Znaki mogą być nadawane po kolei albo losowo wymieszane.
Można też nadawać całe słowa (własne lub losowe z liter grupy).

Wymagania:
    pip install numpy gTTS imageio-ffmpeg
    ffmpeg - systemowy (w PATH) albo z pip: pip install imageio-ffmpeg
    opcjonalnie espeak-ng - głos offline (--engine espeak)

Przykłady:
    python morse_audio.py "A E T"
    python morse_audio.py "A E T" --shuffle --repeat 3 --wpm 15 --pause 1.5 -o aet.mp3
    python morse_audio.py "A E T" "I M N" "S O K" --mode random -n 20 -o lekcja_{group}.mp3
    python morse_audio.py --words KOT DOM "ALA MA KOTA" --shuffle -o slowa.mp3
    python morse_audio.py --words-file slowa.txt --mode random -n 30
    python morse_audio.py "A E T M" --random-words 15 --length 3-5
    python morse_audio.py --words KOT DOM --wpm 20 --farnsworth 8
    python morse_audio.py "A E T" --shuffle -r 3 --separator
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


def soft_beep(freq: float, volume: float, seconds: float) -> np.ndarray:
    """Delikatny sygnał separatora: sinus z miękkim narastaniem i wybrzmieniem
    (kształt dzwoneczka), wyraźnie inny niż ostry ton Morse'a."""
    n = int(SAMPLE_RATE * seconds)
    t = np.arange(n) / SAMPLE_RATE
    attack = min(int(SAMPLE_RATE * 0.01), n)
    env = np.exp(-5 * t / seconds)  # wybrzmiewanie
    env[:attack] *= np.linspace(0, 1, attack)
    env[-attack:] *= np.linspace(1, 0, attack)
    return (np.sin(2 * np.pi * freq * t) * env * volume).astype(np.float32)


def morse_letter(code: str, wpm: float, freq: float, volume: float) -> np.ndarray:
    """Jedna litera: kropka = 1 jednostka, kreska = 3, przerwa wewnątrz = 1."""
    unit = 1.2 / wpm  # standard PARIS
    parts = []
    for i, sym in enumerate(code):
        if i:
            parts.append(silence(unit))
        parts.append(tone(unit * (3 if sym == "-" else 1), freq, volume))
    return np.concatenate(parts)


def spacing(wpm: float, farnsworth: float | None) -> tuple[float, float]:
    """
    Przerwy [s] (między literami, między słowami).
    Bez Farnswortha: 3 i 7 jednostek. Z Farnsworthem (wzór ARRL): litery nadawane
    z prędkością `wpm`, a przerwy wydłużone tak, by średnia prędkość = `farnsworth`.
    """
    unit = 1.2 / wpm
    if not farnsworth or farnsworth >= wpm:
        return 3 * unit, 7 * unit
    delay = (60 * wpm - 37.2 * farnsworth) / (farnsworth * wpm)  # łączny czas przerw na słowo
    return 3 * delay / 19, 7 * delay / 19


def morse_text(text: str, wpm: float, freq: float, volume: float,
               farnsworth: float | None = None) -> np.ndarray:
    """Słowo lub fraza: przerwa między literami = 3 jednostki, między słowami = 7
    (albo dłuższe przy Farnsworthcie)."""
    char_gap, word_gap = spacing(wpm, farnsworth)
    parts = []
    for wi, word in enumerate(text.split()):
        if wi:
            parts.append(silence(word_gap))
        for li, c in enumerate(word):
            if li:
                parts.append(silence(char_gap))
            parts.append(morse_letter(MORSE[c], wpm, freq, volume))
    return np.concatenate(parts)


def spoken_text(item: str, lang: str, spell: bool) -> str:
    """Co ma powiedzieć głos: nazwę litery, całe słowo albo słowo przeliterowane."""
    if lang != "pl":
        return ", ".join(item) if spell and len(item) > 1 else item.lower()
    if len(item) == 1:
        return SPOKEN_PL.get(item, item)
    if spell:
        return ", ".join(SPOKEN_PL.get(c, c) for c in item if not c.isspace())
    return item.lower()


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


def parse_words(words: list[str]) -> list[str]:
    """Normalizuje słowa/frazy (wielkie litery, pojedyncze spacje) i sprawdza znaki."""
    out = []
    for w in words:
        w = " ".join(w.upper().split())
        if not w:
            continue
        bad = sorted({c for c in w if c != " " and c not in MORSE})
        if bad:
            sys.exit(f"Nieznane znaki {''.join(bad)} w słowie '{w}'")
        if w not in out:
            out.append(w)
    if not out:
        sys.exit("Brak słów do nadania")
    return out


def read_words_file(path: str) -> list[str]:
    """Jedno słowo lub fraza w linii; linie zaczynające się od # są pomijane."""
    with open(path, encoding="utf-8") as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.lstrip().startswith("#")]


def random_words(group: list[str], n: int, length: str, rng: random.Random) -> list[str]:
    """n losowych 'słów' z liter grupy; length to np. '5' albo zakres '3-6'."""
    lo, _, hi = length.partition("-")
    lo, hi = int(lo), int(hi or lo)
    return ["".join(rng.choice(group) for _ in range(rng.randint(lo, hi))) for _ in range(n)]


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


def output_name(template: str, name: str, many: bool) -> str:
    if "{group}" in template:
        return template.replace("{group}", name)
    if many:  # kilka plików -> dopisz nazwę grupy przed rozszerzeniem
        base, dot, ext = template.rpartition(".")
        return f"{base}_{name}.{ext}" if dot else f"{template}_{name}"
    return template


def main() -> None:
    p = argparse.ArgumentParser(
        description="Morse + głos: generator audio do nauki, oparty o grupy liter i słowa.",
        epilog='Przykłady:\n'
               '  python morse_audio.py "A E T" "I M N" --shuffle -r 3 -o lekcja.mp3\n'
               '  python morse_audio.py --words KOT DOM TATA --shuffle -o slowa.mp3\n'
               '  python morse_audio.py --words-file slowa.txt --mode random -n 30\n'
               '  python morse_audio.py "A E T M" --random-words 15 --length 3-5',
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("groups", nargs="*",
                   help="grupy liter, każda grupa = osobny plik, np. \"A E T\" \"I M N\"")
    src = p.add_argument_group("słowa")
    src.add_argument("--words", nargs="+", metavar="SŁOWO",
                     help="nadawaj podane słowa (frazę ze spacją podaj w cudzysłowie)")
    src.add_argument("--words-file", metavar="PLIK",
                     help="plik ze słowami: jedno słowo lub fraza w linii (# = komentarz)")
    src.add_argument("--random-words", type=int, metavar="N",
                     help="zamiast pojedynczych liter: N losowych 'słów' z liter każdej grupy")
    src.add_argument("--length", default="5",
                     help="długość losowych słów, np. 5 albo zakres 3-6 (domyślnie 5)")
    src.add_argument("--spell", action="store_true",
                     help="głos literuje słowo (be, a, te) zamiast je wymawiać; "
                          "domyślnie włączone dla --random-words")
    p.add_argument("-o", "--output", default="morse.mp3",
                   help="plik wyjściowy (.wav, .mp3, ...); przy kilku grupach dopisywana jest "
                        "nazwa grupy, można też użyć {group}, np. lekcja_{group}.mp3")
    p.add_argument("-r", "--repeat", type=int, default=1,
                   help="ile razy powtórzyć każdy znak/słowo (domyślnie 1)")
    p.add_argument("-m", "--mode", choices=["order", "cycle", "shuffle", "random"], default="order",
                   help="kolejność: order = A A E E T T, cycle = A E T A E T, "
                        "shuffle = losowo wymieszane (każdy element tyle samo razy), "
                        "random = losowanie z listy (domyślnie order)")
    p.add_argument("--shuffle", action="store_const", const="shuffle", dest="mode",
                   help="skrót dla --mode shuffle")
    p.add_argument("-n", "--count", type=int,
                   help="liczba elementów w trybie random (domyślnie rozmiar listy * repeat)")
    p.add_argument("--seed", type=int, help="ziarno losowania (ta sama kolejność przy kolejnym uruchomieniu)")
    p.add_argument("-w", "--wpm", type=float, default=20, help="prędkość nadawania w słowach/min (domyślnie 20)")
    p.add_argument("-f", "--farnsworth", type=float, metavar="WPM",
                   help="Farnsworth: efektywna prędkość (mniejsza niż --wpm); litery są nadawane "
                        "z prędkością --wpm, a przerwy między nimi są wydłużone")
    p.add_argument("-p", "--pause", type=float, default=1.0,
                   help="przerwa [s] między Morsem a głosem (domyślnie 1.0)")
    p.add_argument("-g", "--gap", type=float, default=1.5,
                   help="przerwa [s] po głosie, przed kolejnym elementem (domyślnie 1.5)")
    p.add_argument("--freq", type=float, default=700, help="częstotliwość tonu w Hz (domyślnie 700)")
    p.add_argument("--volume", type=float, default=0.6, help="głośność tonu 0..1 (domyślnie 0.6)")
    p.add_argument("--lang", default="pl", help="język głosu (domyślnie pl)")
    p.add_argument("--engine", choices=["gtts", "espeak"], default="gtts",
                   help="silnik mowy: gtts (Google, online, ładny głos) lub espeak (offline)")
    p.add_argument("--no-voice", action="store_true", help="tylko Morse, bez głosu")
    sep = p.add_argument_group("separator (delikatny sygnał przed każdą nową parą Morse + głos)")
    sep.add_argument("-s", "--separator", action="store_true", help="włącz separator")
    sep.add_argument("--sep-freq", type=float, default=1200,
                     help="wysokość sygnału separatora w Hz (domyślnie 1200)")
    sep.add_argument("--sep-volume", type=float, default=0.2,
                     help="głośność separatora 0..1 (domyślnie 0.2)")
    sep.add_argument("--sep-length", type=float, default=0.25,
                     help="długość sygnału separatora w s (domyślnie 0.25)")
    sep.add_argument("--sep-pause", type=float, default=0.6,
                     help="cisza [s] po separatorze, przed Morsem (domyślnie 0.6)")
    sep.add_argument("--sep-first", action="store_true",
                     help="separator także przed pierwszą parą")
    args = p.parse_args()
    if args.farnsworth and args.farnsworth >= args.wpm:
        p.error("--farnsworth musi być mniejsze niż --wpm (np. --wpm 20 --farnsworth 10)")
    if args.farnsworth:
        cg, wg = spacing(args.wpm, args.farnsworth)
        print(f"Farnsworth: litery {args.wpm:g} WPM, efektywnie {args.farnsworth:g} WPM "
              f"(przerwa między literami {cg:.2f} s, między słowami {wg:.2f} s)")

    rng = random.Random(args.seed)

    # Lista (nazwa, elementy, literować?) - jeden wpis = jeden plik
    jobs: list[tuple[str, list[str], bool]] = []
    word_list = list(args.words or [])
    if args.words_file:
        word_list += read_words_file(args.words_file)
    if word_list:
        jobs.append(("slowa", parse_words(word_list), args.spell))
    for g in args.groups:
        group = parse_group(g)
        name = "".join(group)
        if args.random_words:
            jobs.append((name, random_words(group, args.random_words, args.length, rng), True))
        else:
            jobs.append((name, group, False))
    if not jobs:
        p.error("podaj grupę liter (np. \"A E T\") albo --words / --words-file")

    voice_cache: dict[str, np.ndarray] = {}
    for name, items, spell in jobs:
        if args.random_words and name != "slowa":
            sequence = [w for w in items for _ in range(args.repeat)]  # już losowe
        else:
            sequence = build_sequence(items, args.repeat, args.mode, args.count, rng)
        print(f"{name}: {' | '.join(sequence)}")

        separator = None
        if args.separator:
            separator = np.concatenate([soft_beep(args.sep_freq, args.sep_volume, args.sep_length),
                                        silence(args.sep_pause)])
        parts = [silence(0.5)]
        for i, item in enumerate(sequence):
            if separator is not None and (i or args.sep_first):
                parts.append(separator)
            parts.append(morse_text(item, args.wpm, args.freq, args.volume, args.farnsworth))
            if not args.no_voice:
                text = spoken_text(item, args.lang, spell)
                if text not in voice_cache:
                    voice_cache[text] = speak(text, args.lang, args.engine)
                parts.append(silence(args.pause))
                parts.append(voice_cache[text])
            parts.append(silence(args.gap))

        audio = np.concatenate(parts)
        out = output_name(args.output, name, len(jobs) > 1)
        save(audio, out)
        print(f"  -> zapisano {out} ({len(audio) / SAMPLE_RATE:.1f} s)")


if __name__ == "__main__":
    main()
