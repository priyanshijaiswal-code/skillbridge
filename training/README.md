# Dataset preparation

This pipeline prepares a local JSONL evaluation/training dataset from a Kaggle CSV. It does **not** train the Groq-hosted Llama model and never sends raw source records to an external service.

It excludes direct-identifying columns including addresses, links, locations, company names, and organization names. The output retains only role-relevant experience, skills, education, certifications, language, job requirements, and the source score.

Run a small local validation first:

```powershell
python training/prepare_dataset.py --input test_pdfs/resume_data.csv --output-dir data/processed --limit 1000
```

Then process the full file by omitting `--limit`. Outputs are deterministic `train.jsonl` (80%), `validation.jsonl` (10%), `test.jsonl` (10%), and `summary.json`.

`matched_skills` and `missing_skills` are heuristic labels derived from the candidate and job skill lists. `weak_skills` remains intentionally empty because this source does not contain verified evidence-quality labels. Review a representative human-labeled subset before using results to tune any model or scoring policy.

## Evaluation

The evaluator sends sanitized records from the held-out test split to the configured Groq model and writes aggregate metrics locally. It defaults to 10 records to control API use:

```powershell
python training/evaluate_model.py
```

Set `--limit 50` only after reviewing expected API usage. The report is written to `data/evaluations/latest.json` and is intentionally excluded from version control.

## Human-review template

Create a 50-record JSONL review queue from the held-out split:

```powershell
python training/create_review_template.py
```

For each record, fill the `review` fields and set `reviewed` to `true`. Keep the heuristic labels unchanged so their quality can be compared with the human-reviewed ground truth.
