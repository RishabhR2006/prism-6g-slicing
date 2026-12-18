# PRISM IEEE paper: "AI-Driven Dynamic Network Slicing in 6G"

The final write-up of PRISM v1 and v1.1, with the v2.2 learned decision policy as a short
extension (December 2026), in IEEE conference format, laid out the way the mentors asked: Abstract,
I Introduction, II System Architecture and Model, III Design and Development, IV Results and
Discussion, V Conclusion, and 13 references.

Authors: Rishabh R., Nakul D. M., Ishaan Balakrishna Duddi, Yashwanth G. (Department of CSE, Amrita
School of Computing, Bengaluru), Navin Kumar (Department of Electronics and Communication, School of
Engineering, Bengaluru) and Satya Kumar V. (Network Call & OAM Team, Samsung R&D Institute India, Bangalore).

| File | What |
|---|---|
| `prism_6g_slicing.tex` | The paper (IEEEtran) |
| `fig_architecture.png` | Fig. 1, system architecture |
| `fig_flowchart.png` | Fig. 2, the 100 ms control loop as a flowchart |
| `fig_timeline.png` | Fig. 3, each slice's share of the carrier over one run (in contract, seed 1) |
| `fig_violations.png` | Fig. 4, SLA-violating windows of the five policies (v1, seeds 1-3) |
| `fig_seeds.png` | Fig. 5, predictive minus reactive PRISM over 8 paired seeds (v1.1) |
| `PRISM_IEEE_Paper_Overleaf.zip` | The .tex and the five figures, ready to upload to Overleaf |
| `make_figures.py` | Rebuilds the five figures from the raw runs in this repository |
| `verify_paper_numbers.py` | Recomputes every simulation number in the paper from the raw runs (100 checks) |

## Get the PDF

Overleaf: New Project > Upload Project > choose `PRISM_IEEE_Paper_Overleaf.zip` > Recompile.
IEEEtran is built into Overleaf.

## Check the numbers

From this folder (Python 3 with numpy, scipy and matplotlib):

```
python -X utf8 verify_paper_numbers.py   # expect: 100 of 100 checks match the raw simulation output
python make_figures.py                   # rewrites the five PNGs; they come out identical
```

Both scripts read only the raw run files in `../v1-single-cell/reports/ns3_reference/runs/`
(v1, 30 runs) and `../v1.1-milestones/runs/` (v1.1, 32 runs); the verification also reads
`../v2.2-combined/runs/` (v2.2) and `../v2.2-combined/diagnostics/gap2/` (three-cell latency).

## Where every number comes from

- Five-policy comparison (3 seeds): `v1-single-cell/reports/NS3_REFERENCE_RESULTS.md`
- Eight-seed forecast-driven vs reactive test: `v1.1-milestones/reports/V1.1_RESULTS.md` and `V1.1_SEED_STATS.json`
- Forecaster validation scores (Table II): `v1.1-milestones/reports/FORECASTER_STUDY_v1.1.md`
- Equations and rules: `v1.1-milestones/orchestrator/orchestrator.py` and `slice_profiles.py`
- Traffic loads: `v1-single-cell/ns3/prism-slice/prism-slice-5g.cc`
- Learned decision policy (Section IV): `v2.2-combined/AI_RESULTS.md` and `AI_REACTIVE_RESULTS.md`
- Three-cell latency (Conclusion): `v2.2-combined/GAPS_1_2_RESULTS.md`
