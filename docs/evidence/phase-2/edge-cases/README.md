# Edge cases

Run on 28 December 2026 with the commit in `commit.txt`. The branches come from [`make_cases.sh`](../../../../tests/engine/make_cases.sh). `results.txt` has one line per run.

| Base and head | What it tests | Verdict |
|---|---|---|
| `empty` to `main` | First deploy, no older version | `Needs attention`: the bucket name can't be checked |
| `broken-base` to `main` | The base version doesn't build | `Could not rehearse` |
| `main` to `sick-base` | The base builds, but the app refuses every request | `Could not rehearse` |
| `main` to `hangs` | An apply that never ends, with a limit of one minute | `Could not rehearse` |
| `main` to `typo` | A mistake in `stuntman.yaml` | `Could not rehearse`, and it names the wrong word |
| `main` to `nonexistent`, `main` to `empty` | A wrong Git ref, and no Terraform code | `Could not rehearse` |
| `main` to `no-traffic` | Nobody checks the app | `Needs attention` |
| `main` to `moved` | A table renamed with a `moved` block | `Needs attention`: the change keeps the rows, **going back loses them** |
| `noisy` to `noisy-change` | A tag that differs in every plan, and a harmless change | `Passed`, with the noise listed |
| `stores` to `stores-lost` | A module, a second region, a number as key, a FIFO queue. A table and a queue are replaced | `Failed`: data was lost in exactly those two |
