# Hard-case test set: 10 Jamendo songs to hand-label

Audio: `data/raw/jamendolyrics/repo/mp3/`. All are Creative Commons; labels are used for evaluation only (non-commercial, not published as chord sheets).

Chosen for spread of genre, language and difficulty. Hip-hop and electronic tracks were left out (little guitar harmony).

| # | File | Genre | Lang | Length | Expected difficulty |
| --- | --- | --- | --- | --- | --- |
| 1 | `Cortez_-_Feel__Stripped_.mp3` | Pop (acoustic) | EN | 4:00 | Easy: start here |
| 2 | `Lower_Loveday_-_Is_It_Right_.mp3` | Indie | EN | 3:00 | Easy–medium |
| 3 | `te_amo_-_fabios_la_nueva_expresion_de_la_cancion.mp3` | Folk | ES | 3:14 | Easy–medium |
| 4 | `l'abandon_-_flo.mp3` | Country | FR | 3:29 | Medium |
| 5 | `Color_Out_-_Falling_Star.mp3` | Rock | EN | 3:42 | Medium (distorted guitars) |
| 6 | `Ich_kann_dich_nicht_vergessen_-_Wingenbach_Frank.mp3` | Rock | DE | 4:18 | Medium |
| 7 | `Moon_I_Mean_-_Wrong_Concept.mp3` | Reggae | EN | 3:40 | Medium (off-beat chords) |
| 8 | `Slingshot_Miracle_-_Whistler.mp3` | Blues | EN | 3:49 | Medium–hard (7th chords) |
| 9 | `Tom_Orlando_-_The_One__feat._Tina_G_.mp3` | R&B | EN | 4:00 | Hard (extended chords) |
| 10 | `Háblame_-_(Talk_to_me)_-_Brunela_Crochenci.mp3` | Jazz | ES | 3:33 | Hard (jazz harmony) |

Reserves, if a song has no clear harmony: `Capotes_à_un_Franc_-_elmanu.mp3` (Country, FR, 3:08), `Freifliegen_-_durch.dick.und.duenn.mp3` (Rock, DE, 4:10).

## How to label

1. Open the mp3 in **Audacity** and add a label track (Edit → Labels → Add Label at Playback Position, `Cmd+.`).
2. Drop a label at each chord change and type the chord. Rough timing is fine: it gets snapped to the nearest beat afterwards.
3. Export: File → Export → Export Labels → `evaluation/labels/<same name>.txt`.

| Write | Meaning |
| --- | --- |
| `G`, `Em` | Major, minor |
| `D7`, `Am7`, `Cmaj7` | Sevenths, only where you clearly hear them |
| `N` | No chord (intro noise, drum break, silence) |
| `X` | Can't tell; excluded from scoring |

Rules: label by ear from scratch, don't look at any model output or online chord sheets. Repeated sections can be copied. About 15–20 min per song.
