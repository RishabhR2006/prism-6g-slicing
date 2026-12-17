"""PRISM v2.2 AI decision-maker.

Every 100 ms a learned policy decides, for every active slice, its provisioning margin (how much
radio it asks for above measured demand) and, for URLLC, its link protection (the MCS back-off the
scheduler applies to URLLC transmissions). The policy is trained against a learned outcome model
(a deep ensemble that predicts, from the slice's state and a candidate action, whether the slice
will miss its SLA in the next period and how many symbols it will use). The orchestrator's rules
R1-R7 stay in force as a safety shield: they turn the AI's choices into quotas and are audited
every period.

Runtime modules (features, mlp, controller) are plain Python: the bridge runs under the
simulator's Python, which has no numpy. Training (train.py) uses PyTorch.
"""
