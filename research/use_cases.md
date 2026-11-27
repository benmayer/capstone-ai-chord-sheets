# Use cases

*November 2026. Background in [`sector_research.md`](sector_research.md) and [`opportunities_risks.md`](opportunities_risks.md).*

Use case 1 lowers the cost of Chleo's core product and is the Round 1 focus. Use case 2 closes a feature gap with competitors, reusing the same chord model. Use case 3 is a small add-on.

## Use case 1: AI-drafted chord and lyric sheets (core)

| Item | Detail |
| --- | --- |
| Problem | Every chord and lyric sheet is transcribed by hand by 20 freelancers. Assumption to validate: 1–2 hours per song |
| Solution | A pipeline listens to a licensed song and drafts a timed chord sheet. A freelancer reviews it instead of starting from scratch |
| How it works | Demucs splits vocals from backing → Whisper transcribes lyrics with timestamps → a pretrained chord model detects chords with confidence scores → an LLM places chords above the lyrics → a freelancer reviews the flagged chords |
| Users | Freelance transcribers (daily users), content team (publishing), Chleo (cost and output) |
| Success criteria | Review time per sheet at least 50% below manual transcription; chord accuracy after review equal to today; cost per published sheet down |
| Why it fits a small company | Targets the biggest variable cost; no new hires; humans stay in the loop |
| Transparency | Each chord shows a confidence score; every run is traced in LangSmith |

## Use case 2: AI practice coach (feature parity)

| Item | Detail |
| --- | --- |
| Problem | Yousician, Ultimate Guitar and Deplike already listen to learners and give feedback. Chleo's platform doesn't, so it falls behind on features |
| Solution | The learner plays along to a song; the app listens through the microphone and shows which chord changes they missed |
| How it works | The same chord model from use case 1 runs on the learner's recording; the result is compared with the song's reference sheet |
| Users | Learners (premium feature), lesson team |
| Success criteria | Feedback matches a teacher's judgement on a test set; learners who use it practise longer or stay subscribed longer (measured in the pilot) |
| Why it fits a small company | Little extra cost because the chord model already exists; the reference sheets come from the licensed catalogue; no copyright issue in the audio (the learner's own playing) |
| Compliance note | Learner recordings are personal data: consent, short retention and deletion on request |

## Use case 3: Difficulty grading

| Item | Detail |
| --- | --- |
| Problem | Sorting songs into beginner, intermediate and advanced levels is manual |
| Solution | Score each song from its chord sheet: chord types, barre chords, changes per minute, tempo |
| Why it fits a small company | Uses data use case 1 already produces; no extra model |
| Role in the capstone | A dashboard metric, not a separate build |

## Comparison

| | Use case 1 | Use case 2 | Use case 3 |
| --- | --- | --- | --- |
| Value | Lower cost per sheet | Feature parity, premium tier, retention | Better course structure |
| Extra build cost | Pipeline (base for the others) | Low: reuses the chord model | Very low |
| Main risk | Chord accuracy on full mixes | Wrong feedback frustrates learners | Grading disagrees with teachers |
| Capstone role | Round 1 POC; MVP option A | Round 1 "next step"; MVP option B | Dashboard metric |
