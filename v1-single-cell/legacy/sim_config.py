# ═══════════════════════════════════════════════
# EDIT ONLY THESE TWO LINES TO CHANGE TOPOLOGY
# ═══════════════════════════════════════════════
NUM_GNB     = 3     # number of mmWave gNBs
UES_PER_GNB = 17    # UEs per gNB (max 50)
# ═══════════════════════════════════════════════

SIM_TIME      = 300
SEED          = 500
FREQUENCY     = 0
TRAFFIC_MODEL = 3

SLICE_CONFIG = {
    "eMBB":  { "rnti_fraction":0.40, "target_throughput_mbps":50.0,  "max_latency_ms":100.0, "max_loss":0.01   },
    "URLLC": { "rnti_fraction":0.30, "target_throughput_mbps":1.0,   "max_latency_ms":1.0,   "max_loss":0.0001 },
    "mIoT":  { "rnti_fraction":0.30, "target_throughput_mbps":0.1,   "max_latency_ms":500.0, "max_loss":0.05   },
}

TOTAL_UES = NUM_GNB * UES_PER_GNB

def get_rnti_ranges():
    ranges = {}
    current = 1
    slices = list(SLICE_CONFIG.items())
    for i, (name, cfg) in enumerate(slices):
        if i == len(slices) - 1:
            hi = UES_PER_GNB
        else:
            hi = current + round(cfg["rnti_fraction"] * UES_PER_GNB) - 1
        ranges[name] = (current, hi)
        current = hi + 1
    return ranges

def get_slice(rnti):
    rnti_mod = ((rnti - 1) % UES_PER_GNB) + 1
    for name, (lo, hi) in get_rnti_ranges().items():
        if lo <= rnti_mod <= hi:
            return name
    return "unknown"

def check_sla(slice_name, throughput_mbps, latency_ms, loss_rate):
    cfg = SLICE_CONFIG[slice_name]
    return (throughput_mbps < cfg["target_throughput_mbps"] or
            latency_ms      > cfg["max_latency_ms"]         or
            loss_rate       > cfg["max_loss"])

def print_config():
    ranges = get_rnti_ranges()
    freq_map = {0:"850MHz(5G)", 1:"3.5GHz(5G)", 2:"28GHz(6G)"}
    print("=" * 55)
    print("  CURRENT SIMULATION CONFIG")
    print("=" * 55)
    print(f"  gNBs         : {NUM_GNB}")
    print(f"  UEs per gNB  : {UES_PER_GNB}")
    print(f"  Total UEs    : {TOTAL_UES}")
    print(f"  Sim time     : {SIM_TIME}s")
    print(f"  Frequency    : {freq_map[FREQUENCY]}")
    print(f"  Seed         : {SEED}")
    print("-" * 55)
    print(f"  {'Slice':<8} {'RNTIs':<12} {'Total UEs':<12} {'Max Latency'}")
    print("-" * 55)
    for name, (lo, hi) in ranges.items():
        print(f"  {name:<8} {str((lo,hi)):<12} {(hi-lo+1)*NUM_GNB:<12} {SLICE_CONFIG[name]['max_latency_ms']}ms")
    print("=" * 55)

if __name__ == "__main__":
    print_config()
