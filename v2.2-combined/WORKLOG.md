# PRISM v2.2 (combined) work log

## Status (14 Dec 2026)

- **Prepared, pre-registered, NOT run.** No v2.2 result exists.
- Folder: `C:\Users\risha\Downloads\PRISM_v2.2_combined` = GitHub `main` at `5d91adc` (v1.1 + Ishaan's
  v2.1) plus branch `v2.2`, pushed to GitHub 14 Dec with pull request #1 for review (main untouched).
- Simulator for v2.2: `~/prism_v22/ns-3-mmwave-oran` in WSL (copied from the Sep 2026 sources in
  `~/drytest/prism_v2`, built by `build.sh`). Older installs untouched.
  **BUILD OK 14 Dec 18:45** (binary sha256 953429d11a9174c3, program sources c6a3d885e39dacd3);
  `--PrintHelp` lists bufferKb/nCells/numerology/eventScale/radioProfile; the 7 prism-slice sources
  match the repository. No simulation has been run.
- Next: friend's review on pull request #1, then `bash run.sh core` (about 15–20 h).

## Timeline

- 14 Dec: Ishaan pushed v2.1 (128 runs, 31 s compressed, raw results not in the repo). Review found:
  H4's gain came from a comparison outside its pre-registration and mixed with an autonomous-teardown
  difference; H2 "met" means R6b decides, with no measured benefit; the density "pass" is a traffic
  calculation; the milestone runs used the 4 MB v1 RLC buffer, not v2's 384 kB.
- 14 Dec: v2.2 prepared:
  - `ns3_bridge.py`: `autonomy` modes `full` (= v2.1 `--autonomy`), `alarms`, `teardown`; CLI
    `--autonomyMode`. Default runs unchanged.
  - `combined_campaign.py` (C1–C5, E1; plans core 32 / all 64 runs; 120 s, 8 seeds, 384 kB buffer).
  - `combined_report.py` (rules of `COMBINED_PREREG.md`; "not run" / "incomplete" when runs are missing).
  - `test_combined.py`: 8 tests OK; v2.1's test_autonomy, test_ts28531, test_slice_priorities still OK.
  - `paper/verify_paper_numbers.py` in this copy: 86 of 86.
  - Wording fixed in README_v2.md (H2, H4, H5 buffer note, density) and top README (v2.2 line).
  - MANIFEST.sha256 updated (58 files).
  - Build finished OK (see status); runner checked: passes `--nCells=1 --bufferKb=384`, reactive runs = orch without forecast.

- 14 Dec (evening): standards added before upload ("orchestrator performance and even should support the
  standards"): S1 = independent audit of every run's TS 28.531/28.532/28.541 record + O-RAN near-RT loop
  timing; S2 = URLLC/eMBB delay under load vs 4G (10 ms), 5G (1 ms at 99.999 %, eMBB 4 ms), 6G (0.5 ms at
  99.99999 %). Same runs, no extra time. test_combined 12 OK on Windows and in WSL (Python 3.10, no numpy).

## Next steps

1. Done 14 Dec: pre-registration on GitHub (branch v2.2, pull request #1). Wait for the review.
2. `bash run.sh core` in Ubuntu; `bash status.sh` to watch.
3. `bash collect.sh`; commit the results and `runs/`.
4. If C1 holds: the first measured gain from an AI feature; then consider `run.sh all`.
