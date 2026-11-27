# Sector research: online guitar education

*November 2026. Condensed from the full market report in [`sources/online_guitar_learning_market.md`](sources/online_guitar_learning_market.md), which links a dated source for every claim. One-page summary: [`sources/client_sector_analysis.pdf`](sources/client_sector_analysis.pdf).*

## Client profile

| Item | Detail |
| --- | --- |
| Client | Chleo, CEO (scenario from the capstone brief) |
| Sector | Online music education: guitar lessons built around songs |
| Size | Small: 20 full-time staff + 20 freelance music transcribers |
| Product | Video lessons, chord sheets, lyric sheets and tabs for licensed commercial songs |
| Current process | Freelancers transcribe each song by hand (assumption to validate: 1–2 hours per song) |
| Concern | AI is not transparent: "what is *the AI*, and how do I sign up?" |

For scale: Yousician, the only player with public accounts, has 118 staff and EUR 53.0M revenue (FY2025, [statutory filing](https://www.asiakastieto.fi/yritykset/fi/yousician-oy/23743640/taloustiedot)). Chleo's company is a niche player at about a third of that headcount.

## Five findings that matter for Chleo

**1. The market is mature and flat; growth comes from retention and features, not new users.** Yousician's revenue held at about EUR 53M from 2023 to 2025. Microsoft closed TakeLessons (2024), and Ubisoft put Rocksmith+ into maintenance mode (2026). Syndicated reports put online music education at USD 4–5B, but that includes piano, tutoring and schools ([Mordor Intelligence, 2026](https://mordorintelligence.com/industry-reports/online-music-education-market)).

**2. AI chords and tabs are now standard.** Ultimate Guitar generates chords from any YouTube link in about 10 minutes ([UG Help Center, May 2026](https://help.ultimate-guitar.com/en/articles/14771579-what-are-the-ai-chords)). Songsterr generates tabs, rated "fairly accurate" but weak on techniques and solos ([heise, ~Apr 2025](https://heise.de/-10356152)). The working model is shifting to "AI generates, humans curate". Muse Group still hires human tabbers, and Yousician hires freelance transcribers.

**3. Licensing is the hardest constraint, with or without AI.** Every song needs publisher licences. Ultimate Guitar signed with thousands of publishers after early tab sites were shut down. Fender paid publishers for algorithmically generated chords in Fender Songs (2019). Rocksmith lost songs when licences expired (2026).

**4. Retention is the biggest commercial lever.** About 90% of beginners quit within a year, mostly in the first 90 days, citing lack of time or slow progress ([Fender research, 2015 data](https://www.fender.com/newsroom/271667-guitar-isn-t-dead-research-shows-learning-to-play-helps-us-live-better-lives/)). 61% of beginners want to learn songs.

**5. AI playing feedback is offered by most competitors.** Yousician scores playing and runs an AI tutor ("June"). Ultimate Guitar has Practice Mode (Jan 2024). Deplike reports 250,000+ active users for its AI feedback app. A platform without it falls behind on features.

## What this means for a 40-person company

- **Cost per sheet must fall.** Competitors produce chord sheets on demand with AI. Chleo's hand-transcribed sheets are more accurate but slower and more expensive.
- **Accuracy is the differentiator.** AI tools are weak on techniques and complex parts. A human-reviewed AI draft gives speed and quality.
- **Feature parity matters.** AI playing feedback is becoming expected. Building it on the same chord model keeps the extra cost low.
- **No AI company has published outcome data** (retention or revenue lift). A pilot with Chleo's own numbers is the only way to prove value.

## Data sources for this project

The brief allows public or synthetic data only. Commercial songs are not used in the demo; in production the system would run on Chleo's licensed catalogue.

| Dataset | Content | Use |
| --- | --- | --- |
| [GuitarSet](https://zenodo.org/record/3371780) | 360 solo guitar recordings with chord labels (open licence) | Chord accuracy evaluation |
| [JamendoLyrics MultiLang](https://github.com/f90/jamendolyrics) | 80 Creative Commons songs with word timestamps | Whisper lyric accuracy (WER) |
| [McGill Billboard](https://ddmal.music.mcgill.ca/research/The_McGill_Billboard_Project_(Chord_Analysis_Dataset)) | Chord annotations for ~900 chart songs, 1958–1991 (no audio) | Dashboard: common chords and progressions |
| [Million Song Dataset](http://millionsongdataset.com/) sample | Key, tempo, year, popularity (no audio) | Dashboard: catalogue overview |
| Market report (own research) | Prices, company financials, AI launches | Dashboard: market context |
| Own recordings | Public-domain songs played by the author | Demo material |

## Evidence gaps

- Subscriber, churn and acquisition-cost data exist for no player except Yousician. Chleo's own data would be needed.
- The 90% quit rate is 2015 data from Fender.
- Royalty rates paid by learning apps are not public.
