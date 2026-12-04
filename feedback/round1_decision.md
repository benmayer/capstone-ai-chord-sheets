# Round 1 decision

## Decision: KEEP

The industry (online guitar lessons), the company (Chleo's platform, 20 staff + 20 freelance transcribers) and both use cases stay as they are. The feedback confirmed that the pipeline works and that the testing is honest, and nothing in it argues for changing direction. Round 2 builds on what is there.

## Feedback summary (instructor, written)

- **Research and testing are strong.** The research is deep, licensing is treated as a real risk, and the testing shows both what the AI does well and where a person is still needed.
- **The dashboard couldn't be seen without Tableau.** Fixed: `dashboard/dashboard_documentation.md` now holds screenshots of the dashboards and every sheet, and the old build guide is gone.
- **The n8n workflow had no screenshot.** Fixed: `poc/workflow_screenshot.png`, shown in `poc/workflow_documentation.md`.
- **Repo housekeeping.** Course material (`brief/`) is removed from the public repo and the status lines are up to date.
- **Open question to keep visible:** do Chleo's existing publisher licences also cover sheets drafted by AI? It stays on the risk list and goes into the Round 2 compliance documents.

## What we take from the instructor's ideas

| Idea | What we do in Round 2 |
| --- | --- |
| The "unsure" flag is right 61% of the time but catches only 25% of errors | Put it in one sentence on the dashboard and in the MVP: it explains why the freelancer still listens to the whole song. Tune the flag threshold to see if it can catch more. |
| Review depth could depend on the style (rock and singer-songwriter about 0.9, jazz and funk 0.58–0.67) | Test it in the pilot design: a short check for easy styles, a full check for hard ones. Goes into `strategic_plan.md` and the ROI scenarios. |
| A suggested capo makes many more songs beginner-friendly (97 → 244 of 890) | An early, visible learner win for the pilot, and a candidate for the MVP sheet view. |
| Open the README with the CEO view | One plain sentence before the technical detail. |

## What we change

- **All AI logic moves into one Python service.** Today n8n calls the LLM that names the song sections. Moving that call into the service means the n8n workflow and the MVP produce the same sheet from the same code, and only one path needs testing. n8n stays as the no-code automation layer: intake, routing to a freelancer, delivery.
- **One measurement gets corrected.** In Round 1 we reported that vocal separation improves lyric timing from 69% to 87%. That comparison was unfair: three songs with no words heard counted as 0% timing, and each setup was scored on different words. Scored on the same songs, timing is a tie (92% vs 91.5%). The lyric error rate result (0.70 → 0.29) stands, and so does the cost model. We fix the metric and report the corrected number.

## What we deepen in Round 2

In priority order:

1. **One code path**: the LLM call moves into the service (above).
2. **Section labels**: first a proper test set and scoring for the section names (verse, chorus…), then improve the prompt against it.
3. **The demo**: a clean, self-hosted interface for the MVP, because the demo is what the panel will remember.
4. **Cold starts**: the GPU service can take minutes to start after a quiet period. For the demo we warm it up beforehand; for Chleo a short wait is fine, because sheets are reviewed later, not live.
5. **Quality**: re-measure lyric timing fairly, tune the flag threshold, and possibly test whether training the chord model further on more songs (jazz, pop) improves it.

Around that: ROI and risk, EU AI Act, GDPR (including learner recordings if the practice coach is built) and the strategic plan with go / no-go gates.

## First idea for the MVP scope

Use case 1, end to end, in one screen:

1. Upload a song or pick a demo song.
2. Watch the pipeline run, stage by stage.
3. Get the chord sheet: chords above the lyrics, unsure chords highlighted.
4. The reviewer corrects a chord and exports the sheet (ChordPro or text).
5. Each correction is saved as a labelled example. That shows how the model could keep improving from the work freelancers already do, without training anything yet.
6. A link to the run's trace in LangSmith, for transparency.

The practice coach (use case 2) stays a next step for the strategic plan, not part of the MVP.
