# LangSmith

See `evaluation/langsmith_documentation.md` for what these show.

- `dataset_guitarset_chords.json`: export of the test dataset `guitarset-chords` (180 GuitarSet clips, input = clip name, output = true chords). Re-create with `evaluation/langsmith_eval.py`.
- `dataset_jamendo_lyrics.json`: export of the test dataset `jamendo-lyrics` (12 songs in 4 languages, input = song id, output = true lyrics with word start times). Re-create with `evaluation/langsmith_lyrics.py`.
- `trace_pipeline.png`: one pipeline run (project chord-sheet-pipeline), tree expanded
- `experiments_compare.png`: dataset guitarset-chords, three experiments compared
