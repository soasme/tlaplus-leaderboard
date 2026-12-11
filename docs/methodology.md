# Methodology

The leaderboard answers one question per track, for every TLA⁺ model checker
that claims to be compatible with TLC: where does it disagree with other
checkers and who is right, which TLA⁺ does it support, and how fast is it? It follows
[tlaplus/model-checker-hardening#435](https://github.com/tlaplus/model-checker-hardening/issues/435).

GitHub Actions produces every published number. The workflow runs each week
and on demand, and publishes the site and its raw results (`results/`) to
the `gh-pages` branch. The result files keep the revision, date and machine of
each run.

## Pins

The leaderboard pins one commit of
[FuzzTLA](https://github.com/tlaplus/model-checker-hardening). That commit pins
TLC and the revision of every checker, and builds each one. To move a
checker to a new revision, move its pin in FuzzTLA, then move FuzzTLA's pin
here. Both tracks run the same TLC: FuzzTLA's. tlaplus/Examples, its TLAPS
modules, and the CommunityModules release are pinned in the `Makefile`.

## No oracle

No checker is an oracle, TLC and Apalache included. Where two results differ,
the leaderboard does not decide who is right; it records a **dispute**, named
for what differs. A dispute counts against a checker only when it is judged
against TLA⁺'s semantics and FuzzTLA files a
[finding](../findings/index.html) against that checker. A finding against TLC
counts against TLC.

## Outcomes

Both correctness tracks compare two results: TLC's and the checker's in a
conformance campaign, or the checker's and the result tlaplus/Examples records
for a model. A verdict comes from the exit status, as TLC defines it: 0 pass,
10 to 14 a violation, 150 and 151 a spec or configuration that cannot be
parsed, and any other status an error. A signal is a crash. When the checker
prints TLC's statistics line (`N states generated, M distinct states found`),
the distinct-state count is compared too.

| Outcome | Group | Means |
|---|---|---|
| agree | agree | the same verdict; for two passes, the same distinct states |
| unsupported | unsupported | the checker cannot parse the spec |
| crash, timeout, out of memory | failed | the checker dies, runs out of time, or holds more memory than a run is allowed |
| unconfirmed | failed | the checker exits 1 for every failure (`errors = "nonzero"`), where the other side finds a violation |
| violation disputed | disputed | one side finds a violation, the other passes |
| error disputed | disputed | one side reports an error, the other does not |
| state count | disputed | both pass, with different numbers of distinct states |

Unsupported features are counted apart from disputes.

## Settling disputes

FuzzTLA's triager (`script/triager.py`) matches each disagreement of a
campaign with the document that explains it, and the leaderboard reads its
answer:

| Judgment | The triager names |
|---|---|
| checker defect | a finding labelled with the checker |
| TLC defect | a finding labelled `tlc` or `sany` |
| documented difference | a conformance document: TLA⁺ leaves the result open, or the tools knowingly differ |
| unresolved | nothing yet: `NEW`, `STATE_COUNT`, or a finding against another tool |

The board orders checkers by checker defects per 1,000 modules, then by
unresolved disputes. TLC's row counts the disputes settled against TLC across
every campaign. An unresolved dispute is a question for a person, not a
defect: judging it against TLA⁺'s semantics, and filing the finding, is how
it becomes one.

## Conformance

FuzzTLA generates random TLA⁺ modules and checks each one with TLC and with
the checker, which it runs as its
[generic checker](https://github.com/tlaplus/model-checker-hardening/blob/main/docs/manual/generic-checker.md).
Each checker gets its own corpus. The settings are the same for all of them,
so each sees the same stream of modules:

- a `pbt` campaign with a fixed seed, including TLC's `-fp` and `-seed`;
- no mutation feedback (`feedback_ratio = 0`): what is generated does not depend
  on the verdicts;
- no known-defect quarantine: every checker is judged on every module, even the
  modules that would hit a defect already filed;
- modules extend neither `Apalache` nor `Variants`, which TLC reads and most
  checkers do not;
- the checker's own preset from FuzzTLA otherwise, with its arguments and its
  `fairness` setting.

A module on which TLC crashes or times out has nothing to compare with, and is
left out. The checker pages list up to three modules for each kind of
disagreement, each with its full text and judgment, so that anyone can
reproduce and judge it.

## Real specs

Every model of [tlaplus/Examples](https://github.com/tlaplus/Examples) whose
manifest records an exhaustive search, its result, and a runtime of at most
one minute on Examples' CI. Models that need TLC's action composition flag are
left out, and so are the models in `SKIP` (`examples.py`), which need a setup
Examples' CI gives them, such as a trace file another workflow writes. Each
checker, TLC included, is compared with the result the manifest records, and
the distinct states when it records them. That result is what the spec's
authors expect and what TLC reached in Examples' CI, so a difference is a
dispute, not a verdict on either side. Each checker, TLC included, runs in a
job of its own. Each model runs with one
worker, killed after 300 seconds or once its processes hold more than 8 GB
of resident memory, half of a hosted runner's, so that one run cannot take the
runner and the checker's other results down with it. The memory cap reads
`/proc`, so it holds on Linux, where CI runs, and not on macOS. The
CommunityModules and TLAPS modules are placed beside the spec, unless the spec has a module of that name. TLC also
gets the CommunityModules jar on its class path, as Examples' CI gives it.
Each checker's command enables what TLC allows by default, such as Manyan's
`-allow-io` for `IOUtils`.

## Performance

Each checker is timed on its own: no number is a ratio to another checker,
TLC included. Each checker runs every model of the real-specs track in its own
job, with one worker.

- *Time* is the median wall-clock time over the models the checker solves,
  that is, reaches the recorded result on within the timeout.
- *Memory* is the median peak resident memory over the same models. TLC's
  includes the JVM's.
- *Total time* is the time of the models every checker solves, all together.
  It is the one time measured on the same models for every checker, and it
  leaves out the models only some checkers solve.

Median time and memory are taken over different models when checkers solve
different models, so the performance page also gives every model's time for
every checker.

GitHub's hosted runners are shared machines, and each checker runs on a
different one. Times vary from run to run by a few percent, and small models
mostly measure startup, which for TLC includes starting the JVM. Treat
differences of less than about 20% as noise.

## Running it yourself

You need JDK 25, Maven, Python with [uv](https://docs.astral.sh/uv/), and the
toolchain of the checker (cargo, a C compiler, or Zig).

```sh
make conformance CHECKER=manyan ENTRIES=1000   # FuzzTLA campaign
make examples CHECKER=manyan                   # tlaplus/Examples
make findings                                  # FuzzTLA's findings
make site                                      # the site, into .obj/site
```

`FUZZTLA=DIR` uses an existing FuzzTLA checkout instead of cloning the pin.

## Joining

A checker joins the board in two steps:

1. Add a generic-checker preset and a build target for it to FuzzTLA
   ([guide](https://github.com/tlaplus/model-checker-hardening/blob/main/docs/manual/generic-checker.md)).
2. Add a table for it to `checkers.toml` here, with the `preset`, the `build`
   target, and the command line that checks a spec (`run`).

The next scheduled run measures it. A checker should exit with TLC's
statuses and print TLC's statistics line. Without them, it can only agree on
pass or fail.

## Charts

Every chart sits beside a table with the same numbers, and draws one number
per checker, on a scale that starts at zero. Checkers are drawn best first:
the fewest defects, disputes, findings, seconds or megabytes, and the most
agreement or recorded results.

## Limits

- A conformance campaign tests what FuzzTLA generates: small modules that
  combine many operators, not large state spaces. The real-specs track covers
  the specs people write.
- Generated modules extend no Apalache module, so the Apalache-specific
  operators are not tested.
- The real-specs track covers only the models Examples can check within a minute.
  Larger models need more time than a hosted runner has.
- Apalache is not measured yet. It is a symbolic checker, so it needs a track of
  its own.
