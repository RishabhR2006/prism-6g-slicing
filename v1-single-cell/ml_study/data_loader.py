import pandas as pd
import numpy as np
import os

DATA_DIR = os.path.expanduser("~/ns-3-mmwave-oran")

def load_e2_pdcp(path):
    df = pd.read_csv(path, sep='\s+', comment='%',
                     names=['start','end','CellId','IMSI','RNTI','LCID',
                            'nTxPDUs','TxBytes','nRxPDUs','RxBytes',
                            'delay','stdDev','min','max',
                            'PduSize','PduStdDev','PduMin','PduMax'])
    df['throughput_mbps'] = (df['TxBytes'] * 8) / ((df['end'] - df['start']) * 1e6)
    df['loss_rate'] = 1 - (df['RxBytes'] / df['TxBytes'].replace(0, np.nan))
    df['loss_rate'] = df['loss_rate'].fillna(0).clip(0, 1)
    df['time'] = pd.to_numeric(df['start'], errors='coerce')
    return df.dropna(subset=['time'])

def load_mac(path):
    df = pd.read_csv(path, sep='\s+', comment='%',
                     names=['time','cellId','IMSI','frame','sframe',
                            'RNTI','mcsTb1','sizeTb1','mcsTb2','sizeTb2','ccId'])
    df['time'] = pd.to_numeric(df['time'], errors='coerce')
    return df.dropna(subset=['time'])

def load_rx(path):
    rows = []
    with open(path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('DL/UL'):
                continue
            parts = line.split()
            if len(parts) < 16:
                continue
            try:
                rows.append({
                    'direction': parts[0],
                    'time':      float(parts[1]),
                    'cellId':    int(parts[7]),
                    'rnti':      int(parts[8]),
                    'tbSize':    int(parts[10]),
                    'mcs':       int(parts[11]),
                    'SINR_dB':   float(parts[13]),
                    'corrupt':   int(parts[14]),
                    'TBler':     float(parts[15]),
                })
            except (ValueError, IndexError):
                continue
    df = pd.DataFrame(rows)
    return df[df['direction'] == 'DL'].copy()

def build_features(e2_df, mac_df, rx_df, window=0.1):
    times = np.arange(e2_df['time'].min(), e2_df['time'].max(), window)
    rows = []
    for t in times:
        mask_e2  = (e2_df['time'] >= t) & (e2_df['time'] < t + window)
        mask_mac = (mac_df['time'] >= t) & (mac_df['time'] < t + window)
        mask_rx  = (rx_df['time']  >= t) & (rx_df['time']  < t + window)
        e2_w  = e2_df[mask_e2]
        mac_w = mac_df[mask_mac]
        rx_w  = rx_df[mask_rx]
        row = {'time': t}
        row['dl_tput_mean_mbps']  = e2_w['throughput_mbps'].mean() if len(e2_w) else 0
        row['dl_tput_total_mbps'] = e2_w['throughput_mbps'].sum()  if len(e2_w) else 0
        row['dl_tput_std']        = e2_w['throughput_mbps'].std()  if len(e2_w) > 1 else 0
        row['dl_tput_max']        = e2_w['throughput_mbps'].max()  if len(e2_w) else 0
        row['delay_mean_ms'] = e2_w['delay'].mean() * 1000  if len(e2_w) else 0
        row['delay_max_ms']  = e2_w['delay'].max()  * 1000  if len(e2_w) else 0
        row['delay_std_ms']  = e2_w['delay'].std()  * 1000  if len(e2_w) > 1 else 0
        row['loss_rate_mean'] = e2_w['loss_rate'].mean() if len(e2_w) else 0
        row['loss_rate_max']  = e2_w['loss_rate'].max()  if len(e2_w) else 0
        row['active_ues']    = e2_w['RNTI'].nunique()
        row['active_cells']  = e2_w['CellId'].nunique()
        row['mcs_mean']      = mac_w['mcsTb1'].mean()   if len(mac_w) else 0
        row['mcs_std']       = mac_w['mcsTb1'].std()    if len(mac_w) > 1 else 0
        row['tb_size_mean']  = mac_w['sizeTb1'].mean()  if len(mac_w) else 0
        row['sinr_mean_db']  = rx_w['SINR_dB'].mean()  if len(rx_w) else 0
        row['sinr_min_db']   = rx_w['SINR_dB'].min()   if len(rx_w) else 0
        row['sinr_std_db']   = rx_w['SINR_dB'].std()   if len(rx_w) > 1 else 0
        row['corrupt_rate']  = rx_w['corrupt'].mean()   if len(rx_w) else 0
        row['tbler_mean']    = rx_w['TBler'].mean()     if len(rx_w) else 0
        row['tx_bytes_total'] = e2_w['TxBytes'].sum() if len(e2_w) else 0
        row['rx_bytes_total'] = e2_w['RxBytes'].sum() if len(e2_w) else 0
        rows.append(row)
    return pd.DataFrame(rows).fillna(0)

def label_sla(df):
    # Thresholds based on actual simulation data percentiles
    # Using 75th percentile as "acceptable" boundary
    df = df.copy()
    lat_thresh  = df['delay_max_ms'].quantile(0.40)    # bottom 40% = OK
    tput_thresh = df['dl_tput_mean_mbps'].quantile(0.25) # top 75% = OK
    loss_thresh = df['loss_rate_max'].quantile(0.40)   # bottom 40% = OK

    print(f"    SLA thresholds (data-driven):")
    print(f"      Max latency:    {lat_thresh:.1f} ms")
    print(f"      Min throughput: {tput_thresh:.2f} Mbps")
    print(f"      Max loss:       {loss_thresh:.3f}")

    df['sla_latency_viol'] = (df['delay_max_ms']      > lat_thresh).astype(int)
    df['sla_tput_viol']    = (df['dl_tput_mean_mbps'] < tput_thresh).astype(int)
    df['sla_loss_viol']    = (df['loss_rate_max']      > loss_thresh).astype(int)
    df['sla_violation']    = ((df['sla_latency_viol'] |
                               df['sla_tput_viol']    |
                               df['sla_loss_viol']) > 0).astype(int)
    return df

if __name__ == "__main__":
    print("Loading simulation data...")
    e2_df  = load_e2_pdcp(f"{DATA_DIR}/DlE2PdcpStats.txt")
    mac_df = load_mac(f"{DATA_DIR}/DlMacStats.txt")
    rx_df  = load_rx(f"{DATA_DIR}/RxPacketTrace.txt")
    print(f"  E2 PDCP rows:   {len(e2_df)}")
    print(f"  MAC rows:       {len(mac_df)}")
    print(f"  RX DL rows:     {len(rx_df)}")
    print("\nBuilding feature matrix (100ms windows)...")
    features = build_features(e2_df, mac_df, rx_df, window=0.1)
    features = label_sla(features)
    print(f"\nFeature matrix shape: {features.shape}")
    print(f"Time range: {features['time'].min():.3f}s → {features['time'].max():.3f}s")
    print(f"SLA violations: {features['sla_violation'].sum()} / {len(features)} "
          f"windows ({features['sla_violation'].mean()*100:.1f}%)")
    print(f"\nData statistics:")
    print(f"  Avg throughput:  {features['dl_tput_mean_mbps'].mean():.2f} Mbps")
    print(f"  Avg latency:     {features['delay_mean_ms'].mean():.2f} ms")
    print(f"  Avg loss rate:   {features['loss_rate_mean'].mean():.3f}")
    out_path = os.path.join(os.environ.get("SLICE_ML_DIR", os.path.dirname(os.path.abspath(__file__))), "data", "features.parquet")
    features.to_parquet(out_path, index=False)
    print(f"\nSaved to {out_path}")
    print("DONE ✓")
