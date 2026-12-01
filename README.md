# morseaudio

Generator plików audio do nauki alfabetu Morse'a, oparty o grupy liter (np. `A E T`). Każda grupa trafia do osobnego pliku. Dla każdego znaku skrypt nadaje go Morse'em, robi zadaną przerwę, a potem głos po polsku mówi, jaka to litera. Znaki mogą iść po kolei albo w losowej kolejności. Można też nadawać całe słowa: własne albo losowe, złożone z liter danej grupy.

## Instalacja

```bash
pip install -r requirements.txt
```

Pakiet `imageio-ffmpeg` dostarcza program `ffmpeg`, więc nie trzeba go instalować osobno (jeśli ffmpeg jest już w systemie, skrypt użyje systemowego). Do pracy bez internetu można zainstalować `espeak-ng` i użyć `--engine espeak`.

## Przykłady

Jedna grupa, każda litera 3 razy, losowo wymieszane:
```bash
python morse_audio.py "A E T" --shuffle --repeat 3 --wpm 18 --pause 1.5 -o aet.mp3
```

Kilka grup naraz, po 20 losowych znaków z każdej (powstaną `lekcja_AET.mp3`, `lekcja_IMN.mp3`, `lekcja_SOK.mp3`):
```bash
python morse_audio.py "A E T" "I M N" "S O K" --mode random -n 20 -o lekcja.mp3
```

Bez internetu (głos espeak-ng):
```bash
python morse_audio.py "A E T" --engine espeak -o aet.wav
```

Grupę można zapisać jako `"A E T"`, `AET` albo `A,E,T`.

## Słowa

Własne słowa (frazę ze spacją podaj w cudzysłowie) – głos wymawia całe słowo:
```bash
python morse_audio.py --words KOT DOM "ALA MA KOTA" --shuffle -r 2 -o slowa.mp3
```

Słowa z pliku (jedno słowo lub fraza w linii, `#` to komentarz; przykład: `przyklad_slowa.txt`):
```bash
python morse_audio.py --words-file przyklad_slowa.txt --mode random -n 30 -o slowa.mp3
```

Losowe „słowa” złożone tylko z liter grupy – głos je literuje (np. „te, a, em”):
```bash
python morse_audio.py "A E T M" --random-words 15 --length 3-5 -o grupy.mp3
```

`--spell` sprawia, że głos literuje także zwykłe słowa zamiast je wymawiać. Między literami w słowie jest przerwa 3 jednostek, między słowami frazy 7 jednostek (standard).

## Farnsworth

Litery nadawane szybko (`--wpm`), ale z wydłużonymi przerwami między literami i słowami, tak żeby średnia prędkość wynosiła `--farnsworth`. Dzięki temu od początku uczysz się brzmienia znaku przy docelowej prędkości, a masz czas na rozpoznanie.

```bash
python morse_audio.py --words KOT DOM "ALA MA KOTA" --wpm 20 --farnsworth 8 -o slowa.mp3
python morse_audio.py "A E T M" --random-words 15 --wpm 20 --farnsworth 10 -o grupy.mp3
```

Przerwy liczone są wzorem ARRL. `--farnsworth` musi być mniejsze niż `--wpm`. Przy pojedynczych literach zmienia się tylko brzmienie znaku (ustawione przez `--wpm`), bo odstęp między literami wyznaczają tam `--pause` i `--gap`.

## Separator

`--separator` (`-s`) dodaje delikatny, krótki sygnał przed każdą nową parą „Morse + głos”, żeby słuchacz wiedział, kiedy zaczyna się kolejny znak lub słowo. Sygnał jest cichszy, wyższy i miękko wybrzmiewa, więc nie myli się z tonem Morse'a.

```bash
python morse_audio.py "A E T" --shuffle -r 3 --separator -o aet.mp3
python morse_audio.py --words KOT DOM -s --sep-first --sep-freq 900 -o slowa.mp3
```

| Opcja | Co robi | Domyślnie |
|---|---|---|
| `--separator` / `-s` | włącza separator | — |
| `--sep-freq` | wysokość sygnału w Hz | 1200 |
| `--sep-volume` | głośność 0..1 | 0.2 |
| `--sep-length` | długość sygnału w s | 0.25 |
| `--sep-pause` | cisza po sygnale, przed Morse'em, w s | 0.6 |
| `--sep-first` | sygnał także przed pierwszą parą | — |

## Kolejność znaków (`--mode`)

| Tryb | Przykład dla `A E T`, `-r 2` |
|---|---|
| `order` (domyślny) | A A E E T T |
| `cycle` | A E T A E T |
| `shuffle` (lub `--shuffle`) | np. E A T E A T – każdy znak tyle samo razy, losowo |
| `random` | `-n` losowań z grupy, np. T A E A T E A ... |

W trybach losowych ten sam znak nie pojawia się dwa razy pod rząd. `--seed 123` daje powtarzalną kolejność.

## Parametry

| Opcja | Co robi | Domyślnie |
|---|---|---|
| `--repeat` / `-r` | ile razy powtórzyć każdy znak | 1 |
| `--mode` / `-m` | kolejność: `order`, `cycle`, `shuffle`, `random` | order |
| `--count` / `-n` | liczba znaków w trybie `random` | rozmiar grupy × repeat |
| `--seed` | ziarno losowania | — |
| `--wpm` / `-w` | prędkość nadawania (słowa na minutę, wzorzec PARIS) | 20 |
| `--farnsworth` / `-f` | efektywna prędkość Farnswortha (mniejsza niż `--wpm`) | — |
| `--pause` / `-p` | przerwa w sekundach między Morse'em a głosem | 1.0 |
| `--gap` / `-g` | przerwa po głosie, przed następnym znakiem | 1.5 |
| `--freq` | wysokość tonu w Hz | 700 |
| `--volume` | głośność tonu 0..1 | 0.6 |
| `--engine` | `gtts` (głos Google, online) albo `espeak` (offline) | gtts |
| `--lang` | język głosu | pl |
| `--words` | nadawaj podane słowa | — |
| `--words-file` | nadawaj słowa z pliku | — |
| `--random-words` | N losowych słów z liter każdej grupy | — |
| `--length` | długość losowych słów, np. `5` lub `3-6` | 5 |
| `--spell` | głos literuje słowo zamiast je wymawiać | — |
| `--no-voice` | sam Morse, bez głosu | — |
| `-o` | plik wyjściowy; przy kilku grupach dopisywana jest nazwa grupy, można też użyć `{group}` | morse.mp3 |

Obsługiwane znaki: A–Z, polskie litery (Ą Ć Ę Ł Ń Ó Ś Ź Ż), cyfry 0–9 oraz `. , ? / =`.
