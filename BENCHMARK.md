# Retrieval and prompt benchmark

Both modes use the same [labeled questions](evaluation.json). The benchmark supplies the route, task and standard filters, then runs the real ranking and prompt-building functions. The expected source ID is used only for scoring.

## Results

| Questions | Mode | Planned calls | Prompt tokens | Expected source in context | Different plan also present |
| --- | --- | ---: | ---: | ---: | ---: |
| FAQ | Standard | 12 | 2,842 | 6/6 | — |
| FAQ | Simplified | 12 | 1,267 | 6/6 | — |
| Product | Standard | 32 | 3,058 | 8/8 | 0/3 |
| Product | Simplified | 24 | 2,665 | 8/8 | 2/3 |
| All | Standard | 44 | 5,900 | 14/14 | 0/3 |
| All | Simplified | 36 | 3,932 | 14/14 | 2/3 |

The token count covers every prompt string, including the final answer prompt, using tiktoken’s o200k_base encoding. It excludes chat formatting and generated output. Planned calls count one request per prompt. This run made zero hosted requests.

A hit means the expected article appeared anywhere in the context. Standard FAQ always includes all six articles. Mixed plans count questions naming a plan where the context also includes an article for a different plan.

## Per-question evidence

The source columns list retrieved IDs in the order sent to the answer prompt. The standard FAQ column uses “all six” for brevity.

| Expected source | Standard tokens | Simplified tokens | Standard sources | Simplified sources |
| --- | ---: | ---: | --- | --- |
| reset-password | 475 | 217 | all six | reset-password, sign-out-devices |
| change-account-email | 473 | 209 | all six | change-account-email, reset-password |
| download-invoice | 471 | 203 | all six | download-invoice, cancel-subscription |
| update-payment-method | 473 | 206 | all six | update-payment-method, cancel-subscription |
| sign-out-devices | 475 | 218 | all six | sign-out-devices, cancel-subscription |
| cancel-subscription | 475 | 214 | all six | cancel-subscription, reset-password |
| invite-teammates | 359 | 330 | invite-teammates | invite-teammates, connect-calendar, import-contacts |
| basic-csv-export | 364 | 337 | basic-csv-export | basic-csv-export, pro-csv-export, import-contacts |
| pro-csv-export | 366 | 337 | pro-csv-export | pro-csv-export, basic-csv-export, import-contacts |
| create-workspace | 414 | 330 | create-workspace, invite-teammates | create-workspace, invite-teammates, basic-csv-export |
| import-contacts | 369 | 341 | import-contacts | import-contacts, basic-csv-export, pro-csv-export |
| restore-report | 471 | 329 | restore-report, basic-csv-export, pro-csv-export | restore-report, pro-csv-export, basic-csv-export |
| fix-notifications | 354 | 329 | fix-notifications | fix-notifications, restore-report, invite-teammates |
| connect-calendar | 361 | 332 | connect-calendar | connect-calendar, invite-teammates, create-workspace |

## Limits

These examples exercise one question per article. They do not measure routing accuracy, answer correctness, hosted latency or actual charges. A prompt can contain the right article alongside misleading ones. Compare the returned citations with the policies.

Regenerate this file from the project directory with `python benchmark.py > BENCHMARK.md`. See [the README](README.md) for setup.
