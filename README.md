# morseaudio

Generator plików audio do nauki alfabetu Morse'a. Dla każdego znaku skrypt nadaje go Morse'em, robi zadaną przerwę, a potem głos po polsku mówi, jaka to litera.

## Instalacja

```bash
pip install -r requirements.txt
```

Potrzebny jest też `ffmpeg`. Do pracy bez internetu można zainstalować `espeak-ng` i użyć `--engine espeak`.

## Przykłady

```bash
python morse_audio.py ABC --repeat 3 --wpm 18 --pause 1.5 -o abc.mp3
python morse_audio.py KMRSUAPTLOWI --repeat 2 --wpm 20 --pause 2 --shuffle -o lekcja.mp3
python morse_audio.py SOS --engine espeak -o sos.wav
```

## Parametry

| Opcja | Co robi | Domyślnie |
|---|---|---|
| `--repeat` / `-r` | ile razy powtórzyć każdy znak | 1 |
| `--wpm` / `-w` | prędkość nadawania (słowa na minutę, wzorzec PARIS) | 20 |
| `--pause` / `-p` | przerwa w sekundach między Morse'em a głosem | 1.0 |
| `--gap` / `-g` | przerwa po głosie, przed następnym znakiem | 1.5 |
| `--freq` | wysokość tonu w Hz | 700 |
| `--volume` | głośność tonu 0..1 | 0.6 |
| `--engine` | `gtts` (głos Google, online) albo `espeak` (offline) | gtts |
| `--lang` | język głosu | pl |
| `--shuffle` | losowa kolejność znaków | — |
| `--no-voice` | sam Morse, bez głosu | — |
| `-o` | plik wyjściowy (`.wav`, `.mp3`, ...) | morse.wav |

Obsługiwane znaki: A–Z, polskie litery (Ą Ć Ę Ł Ń Ó Ś Ź Ż), cyfry 0–9 oraz `. , ? / =`.
