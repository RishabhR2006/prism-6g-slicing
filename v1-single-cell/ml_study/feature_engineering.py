"""
Task 1.3 — Complete Feature Engineering
Extracts ALL KPIs: PRB, CQI, RSRP/RSRQ, buffer,
sliding windows, inter-slice correlations, derivatives.
Target: 40-60 features, 50,000+ rows
"""
import pandas as pd
import numpy as np
import os, time, warnings
warnings.filterwarnings('ignore')

DATA_DIR = os.path.expanduser("~/ns-3-mmwave-oran")
OUT_DIR  = os.path.join(os.environ.get("SLICE_ML_DIR", os.path.dirname(os.path.abspath(__file__))), "data")
WINDOW   = 1.0   # 1-second resolution as per Task 1.3

# ── SLICE MAPPING ─────────────────────────────────────────
UES_PER_GNB = 17
def get_slice(rnti):
    r = ((rnti - 1) % UES_PER_GNB) + 1
    if r <= 7:  return "eMBB"
    if r <= 12: return "URLLC"
    return "mIoT"

# ═══════════════════════════════════════════════════════════
# LOADERS
# ═══════════════════════════════════════════════════════════

def load_e2_pdcp(path):
    print("  Loading DlE2PdcpStats...")
    df = pd.read_csv(path, sep=r'\s+', comment='%',
        names=['start','end','CellId','IMSI','RNTI','LCID',
               'nTxPDUs','TxBytes','nRxPDUs','RxBytes',
               'delay','stdDev','min','max',
               'PduSize','PduStdDev','PduMin','PduMax'],
        on_bad_lines='skip')
    df['time'] = pd.to_numeric(df['start'], errors='coerce')
    df = df.dropna(subset=['time'])
    df['throughput_mbps'] = (df['TxBytes']*8) / \
        ((df['end']-df['start']).replace(0,np.nan)*1e6)
    df['loss_rate'] = 1-(df['RxBytes']/
        df['TxBytes'].replace(0,np.nan))
    df['loss_rate'] = df['loss_rate'].fillna(0).clip(0,1)
    df['slice'] = df['RNTI'].apply(get_slice)
    print(f"    {len(df)} rows, time {df['time'].min():.1f}–{df['time'].max():.1f}s")
    return df

def load_mac(path):
    print("  Loading DlMacStats (PRB)...")
    df = pd.read_csv(path, sep=r'\s+', comment='%',
        names=['time','cellId','IMSI','frame','sframe',
               'RNTI','mcsTb1','sizeTb1','mcsTb2','sizeTb2','ccId'],
        on_bad_lines='skip')
    df['time'] = pd.to_numeric(df['time'], errors='coerce')
    df = df.dropna(subset=['time'])
    df['slice'] = df['RNTI'].apply(get_slice)
    print(f"    {len(df)} rows")
    return df

def load_rx(path):
    print("  Loading RxPacketTrace (SINR/CQI)...")
    rows = []
    with open(path,'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('DL/UL'): continue
            p = line.split()
            if len(p) < 16: continue
            try:
                rows.append({
                    'direction': p[0],
                    'time':      float(p[1]),
                    'cellId':    int(p[7]),
                    'rnti':      int(p[8]),
                    'tbSize':    int(p[10]),
                    'mcs':       int(p[11]),
                    'SINR_dB':   float(p[13]),
                    'corrupt':   int(p[14]),
                    'TBler':     float(p[15]),
                })
            except: continue
    df = pd.DataFrame(rows)
    dl = df[df['direction']=='DL'].copy()
    dl['slice'] = dl['rnti'].apply(get_slice)
    print(f"    {len(dl)} DL rows")
    return dl

def load_rsrp(path):
    print("  Loading LteDlRsrpSinrStats (RSRP/RSRQ)...")
    df = pd.read_csv(path, sep=r'\s+', comment='%',
        names=['time','cellId','IMSI','RNTI','rsrp','sinr','ccId'],
        on_bad_lines='skip')
    df['time'] = pd.to_numeric(df['time'], errors='coerce')
    df = df.dropna(subset=['time'])
    df['rsrp_dbm'] = 10*np.log10(df['rsrp'].clip(1e-20)*1000)
    df['sinr_db']  = 10*np.log10(df['sinr'].clip(1e-20))
    print(f"    {len(df)} rows")
    return df

def load_buffer(path):
    print("  Loading RlcAmBufferSize (Buffer occupancy)...")
    df = pd.read_csv(path, sep=r'\s+', comment='%',
        names=['time','cellId','RNTI','lcId','bufSize'],
        on_bad_lines='skip')
    df['time'] = pd.to_numeric(df['time'], errors='coerce')
    df = df.dropna(subset=['time'])
    df['slice'] = df['RNTI'].apply(get_slice)
    print(f"    {len(df)} rows")
    return df

def load_sinr_time(path):
    print("  Loading MmWaveSinrTime (mmWave SINR/CQI)...")
    df = pd.read_csv(path, sep=r'\s+', comment='%',
        names=['time','cellId','RNTI','sinr_mmwave'],
        on_bad_lines='skip')
    df['time'] = pd.to_numeric(df['time'], errors='coerce')
    df = df.dropna(subset=['time'])
    # CQI approximation from SINR
    df['cqi'] = pd.cut(df['sinr_mmwave'],
        bins=[-np.inf,-6,-4,-2,0,2,4,6,8,10,
               12,14,16,18,20,np.inf],
        labels=range(0,15)).astype(float)
    df['slice'] = df['RNTI'].apply(get_slice)
    print(f"    {len(df)} rows")
    return df

def load_sched(path):
    print("  Loading EnbSchedAllocTraces (PRB allocation)...")
    df = pd.read_csv(path, sep=r'\s+', comment='%',
        names=['frame','subF','slot','rnti','firstSym',
               'numSym','type','tddMode','retxNum','ccId'],
        on_bad_lines='skip')
    # Drop header row if it was read as data
    df = df[df['frame'] != 'frame']
    df['frame'] = pd.to_numeric(df['frame'], errors='coerce')
    df['subF']  = pd.to_numeric(df['subF'],  errors='coerce')
    df['rnti']  = pd.to_numeric(df['rnti'],  errors='coerce')
    df['numSym']= pd.to_numeric(df['numSym'],errors='coerce')
    df = df.dropna(subset=['frame','subF'])
    # Convert frame/subframe to time
    df['time'] = (df['frame']*10 + df['subF']) / 1000.0
    df = df.dropna(subset=['time'])
    df['prb_count'] = df['numSym']
    df['slice'] = df['rnti'].apply(get_slice)
    print(f"    {len(df)} rows")
    return df

# ═══════════════════════════════════════════════════════════
# FEATURE BUILDER
# ═══════════════════════════════════════════════════════════

def build_full_features(e2, mac, rx, rsrp, buf, sinr_t, sched, window=1.0):
    t_min = max(e2['time'].min(), 0.5)
    t_max = e2['time'].max()
    times = np.arange(t_min, t_max, window)
    print(f"  Building {len(times)} time windows ({window}s each)...")

    rows = []
    for t in times:
        t1 = t + window
        row = {'time': t}

        # ── 1. PDCP Features ──────────────────────────────
        w = e2[(e2['time']>=t)&(e2['time']<t1)]
        if len(w) == 0:
            continue

        # Overall network
        row['dl_tput_mean']   = w['throughput_mbps'].mean()
        row['dl_tput_total']  = w['throughput_mbps'].sum()
        row['dl_tput_std']    = w['throughput_mbps'].std() or 0
        row['dl_tput_p95']    = w['throughput_mbps'].quantile(0.95)
        row['dl_tput_max']    = w['throughput_mbps'].max()
        row['delay_mean_ms']  = w['delay'].mean()*1000
        row['delay_max_ms']   = w['delay'].max()*1000
        row['delay_std_ms']   = (w['delay'].std() or 0)*1000
        row['delay_p95_ms']   = w['delay'].quantile(0.95)*1000
        row['loss_mean']      = w['loss_rate'].mean()
        row['loss_max']       = w['loss_rate'].max()
        row['loss_std']       = w['loss_rate'].std() or 0
        row['active_ues']     = w['RNTI'].nunique()
        row['active_cells']   = w['CellId'].nunique()
        row['tx_bytes']       = w['TxBytes'].sum()
        row['rx_bytes']       = w['RxBytes'].sum()

        # Per-slice throughput
        for sl in ['eMBB','URLLC','mIoT']:
            ws = w[w['slice']==sl]
            row[f'tput_{sl}']  = ws['throughput_mbps'].mean() if len(ws) else 0
            row[f'delay_{sl}'] = ws['delay'].mean()*1000 if len(ws) else 0
            row[f'loss_{sl}']  = ws['loss_rate'].mean() if len(ws) else 0
            row[f'ues_{sl}']   = ws['RNTI'].nunique()

        # ── 2. MAC / PRB Features ─────────────────────────
        wm = mac[(mac['time']>=t)&(mac['time']<t1)]
        row['mcs_mean']      = wm['mcsTb1'].mean() if len(wm) else 0
        row['mcs_std']       = (wm['mcsTb1'].std() or 0) if len(wm) else 0
        row['tb_size_mean']  = wm['sizeTb1'].mean() if len(wm) else 0

        # PRB utilization per slice
        for sl in ['eMBB','URLLC','mIoT']:
            wms = wm[wm['slice']==sl]
            row[f'mcs_{sl}'] = wms['mcsTb1'].mean() if len(wms) else 0

        # ── 3. Scheduler / PRB Allocation ─────────────────
        ws2 = sched[(sched['time']>=t)&(sched['time']<t1)]
        total_prb = ws2['prb_count'].sum() if len(ws2) else 0
        row['prb_total'] = total_prb
        for sl in ['eMBB','URLLC','mIoT']:
            wss = ws2[ws2['slice']==sl]
            sl_prb = wss['prb_count'].sum() if len(wss) else 0
            row[f'prb_{sl}'] = sl_prb
            row[f'prb_util_{sl}'] = sl_prb/max(total_prb,1)

        # ── 4. PHY / SINR / CQI ───────────────────────────
        wr = rx[(rx['time']>=t)&(rx['time']<t1)]
        row['sinr_mean']    = wr['SINR_dB'].mean() if len(wr) else 0
        row['sinr_min']     = wr['SINR_dB'].min()  if len(wr) else 0
        row['sinr_std']     = (wr['SINR_dB'].std() or 0) if len(wr) else 0
        row['corrupt_rate'] = wr['corrupt'].mean() if len(wr) else 0
        row['tbler']        = wr['TBler'].mean()   if len(wr) else 0

        # CQI from mmWave SINR
        wst = sinr_t[(sinr_t['time']>=t)&(sinr_t['time']<t1)]
        row['sinr_mmwave_mean'] = wst['sinr_mmwave'].mean() if len(wst) else 0
        row['sinr_mmwave_min']  = wst['sinr_mmwave'].min()  if len(wst) else 0
        row['cqi_mean']         = wst['cqi'].mean() if len(wst) else 0
        row['cqi_min']          = wst['cqi'].min()  if len(wst) else 0

        # ── 5. RSRP / RSRQ ────────────────────────────────
        wr2 = rsrp[(rsrp['time']>=t)&(rsrp['time']<t1)]
        row['rsrp_mean'] = wr2['rsrp_dbm'].mean() if len(wr2) else -140
        row['rsrp_min']  = wr2['rsrp_dbm'].min()  if len(wr2) else -140
        row['sinr_lte_mean'] = wr2['sinr_db'].mean() if len(wr2) else 0

        # ── 6. Buffer Occupancy ───────────────────────────
        wb = buf[(buf['time']>=t)&(buf['time']<t1)]
        row['buf_mean']  = wb['bufSize'].mean() if len(wb) else 0
        row['buf_max']   = wb['bufSize'].max()  if len(wb) else 0
        row['buf_total'] = wb['bufSize'].sum()  if len(wb) else 0
        for sl in ['eMBB','URLLC','mIoT']:
            wbs = wb[wb['slice']==sl]
            row[f'buf_{sl}'] = wbs['bufSize'].mean() if len(wbs) else 0

        rows.append(row)

    df = pd.DataFrame(rows).fillna(0)
    print(f"  Base features: {len(df.columns)-1} features, {len(df)} rows")
    return df

# ═══════════════════════════════════════════════════════════
# SLIDING WINDOW STATS (Task 3.3)
# ═══════════════════════════════════════════════════════════

def add_sliding_windows(df):
    print("  Adding sliding window statistics...")
    base_cols = ['dl_tput_mean','delay_mean_ms','loss_mean',
                 'sinr_mean','cqi_mean','buf_mean',
                 'prb_total','active_ues']

    new_cols = {}
    for col in base_cols:
        if col not in df.columns: continue
        s = df[col]
        # 60-second window (60 rows at 1s resolution)
        new_cols[f'{col}_mean_60s'] = s.rolling(60,min_periods=1).mean()
        new_cols[f'{col}_std_60s']  = s.rolling(60,min_periods=1).std().fillna(0)
        new_cols[f'{col}_p95_60s']  = s.rolling(60,min_periods=1).quantile(0.95)
        # 300-second window
        new_cols[f'{col}_mean_300s']= s.rolling(min(300,len(df)),min_periods=1).mean()
        new_cols[f'{col}_std_300s'] = s.rolling(min(300,len(df)),min_periods=1).std().fillna(0)

    df = pd.concat([df, pd.DataFrame(new_cols)], axis=1)
    print(f"  After sliding windows: {len(df.columns)-1} features")
    return df

# ═══════════════════════════════════════════════════════════
# INTER-SLICE CORRELATIONS (Task 3.3)
# ═══════════════════════════════════════════════════════════

def add_inter_slice(df):
    print("  Adding inter-slice correlation features...")
    new_cols = {}

    # Throughput ratios between slices
    new_cols['tput_embb_urllc_ratio'] = (
        df['tput_eMBB'] / (df['tput_URLLC']+1e-6))
    new_cols['tput_embb_miot_ratio']  = (
        df['tput_eMBB'] / (df['tput_mIoT']+1e-6))

    # Delay difference between slices
    new_cols['delay_embb_urllc_diff'] = (
        df['delay_eMBB'] - df['delay_URLLC'])
    new_cols['delay_embb_miot_diff']  = (
        df['delay_eMBB'] - df['delay_mIoT'])

    # PRB competition (how much eMBB is taking from URLLC)
    new_cols['prb_embb_urllc_ratio']  = (
        df['prb_eMBB'] / (df['prb_URLLC']+1e-6))

    # Loss imbalance across slices
    new_cols['loss_imbalance'] = (
        df[['loss_eMBB','loss_URLLC','loss_mIoT']].std(axis=1))

    # Total slice load
    new_cols['total_slice_load'] = (
        df['tput_eMBB'] + df['tput_URLLC'] + df['tput_mIoT'])

    # Network efficiency
    new_cols['net_efficiency'] = (
        df['rx_bytes'] / (df['tx_bytes']+1e-6))

    df = pd.concat([df, pd.DataFrame(new_cols)], axis=1)
    print(f"  After inter-slice: {len(df.columns)-1} features")
    return df

# ═══════════════════════════════════════════════════════════
# RATE OF CHANGE DERIVATIVES (Task 3.3)
# ═══════════════════════════════════════════════════════════

def add_derivatives(df):
    print("  Adding rate-of-change derivatives...")
    deriv_cols = ['dl_tput_mean','delay_mean_ms','loss_mean',
                  'sinr_mean','buf_mean','active_ues','prb_total']
    new_cols = {}
    for col in deriv_cols:
        if col not in df.columns: continue
        # First derivative (rate of change)
        new_cols[f'd_{col}_dt'] = df[col].diff().fillna(0)
        # Second derivative (acceleration)
        new_cols[f'd2_{col}_dt2'] = df[col].diff().diff().fillna(0)

    df = pd.concat([df, pd.DataFrame(new_cols)], axis=1)
    print(f"  After derivatives: {len(df.columns)-1} features")
    return df

# ═══════════════════════════════════════════════════════════
# SLA LABELS
# ═══════════════════════════════════════════════════════════

def add_labels(df):
    print("  Adding SLA violation labels...")
    # Data-driven thresholds
    lat_thresh  = df['delay_mean_ms'].quantile(0.50)
    tput_thresh = df['dl_tput_mean'].quantile(0.25)
    loss_thresh = df['loss_mean'].quantile(0.50)
    buf_thresh  = df['buf_mean'].quantile(0.75)

    df['sla_latency_viol'] = (df['delay_mean_ms']  > lat_thresh).astype(int)
    df['sla_tput_viol']    = (df['dl_tput_mean']   < tput_thresh).astype(int)
    df['sla_loss_viol']    = (df['loss_mean']       > loss_thresh).astype(int)
    df['sla_buf_viol']     = (df['buf_mean']        > buf_thresh).astype(int)

    # Per-slice SLA violations
    for sl in ['eMBB','URLLC','mIoT']:
        lt = df[f'delay_{sl}'].quantile(0.50)
        tt = df[f'tput_{sl}'].quantile(0.25)
        df[f'sla_{sl}'] = (
            (df[f'delay_{sl}'] > lt) |
            (df[f'tput_{sl}']  < tt)
        ).astype(int)

    # Master label
    df['sla_violation'] = (
        df[['sla_latency_viol','sla_tput_viol',
            'sla_loss_viol']].any(axis=1)).astype(int)

    print(f"    SLA violation rate: {df['sla_violation'].mean()*100:.1f}%")
    print(f"    eMBB violations:    {df['sla_eMBB'].mean()*100:.1f}%")
    print(f"    URLLC violations:   {df['sla_URLLC'].mean()*100:.1f}%")
    print(f"    mIoT violations:    {df['sla_mIoT'].mean()*100:.1f}%")
    return df

# ═══════════════════════════════════════════════════════════
# STRATIFIED SPLIT (Task 3.4)
# ═══════════════════════════════════════════════════════════

def stratified_split(df):
    print("  Stratified train/val/test split (70/15/15)...")
    from sklearn.model_selection import StratifiedShuffleSplit

    X = df.drop(columns=['sla_violation'])
    y = df['sla_violation']

    # First split: 70% train, 30% temp
    sss1 = StratifiedShuffleSplit(n_splits=1,
                                   test_size=0.30,
                                   random_state=42)
    train_idx, temp_idx = next(sss1.split(X, y))

    # Second split: 50/50 of temp = 15% val, 15% test
    sss2 = StratifiedShuffleSplit(n_splits=1,
                                   test_size=0.50,
                                   random_state=42)
    val_idx, test_idx = next(sss2.split(
        X.iloc[temp_idx], y.iloc[temp_idx]))

    train = df.iloc[train_idx]
    val   = df.iloc[temp_idx[val_idx]]
    test  = df.iloc[temp_idx[test_idx]]

    print(f"    Train: {len(train)} rows "
          f"({train['sla_violation'].mean()*100:.1f}% viol)")
    print(f"    Val:   {len(val)} rows "
          f"({val['sla_violation'].mean()*100:.1f}% viol)")
    print(f"    Test:  {len(test)} rows "
          f"({test['sla_violation'].mean()*100:.1f}% viol)")
    return train, val, test

# ═══════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════

def main():
    print("=" * 60)
    print("  TASK 1.3 — FULL FEATURE ENGINEERING")
    print("=" * 60)
    t0 = time.time()

    # Load all KPI files
    print("\n[1] Loading KPI files...")
    e2    = load_e2_pdcp(f"{DATA_DIR}/DlE2PdcpStats.txt")
    mac   = load_mac(f"{DATA_DIR}/DlMacStats.txt")
    rx    = load_rx(f"{DATA_DIR}/RxPacketTrace.txt")
    rsrp  = load_rsrp(f"{DATA_DIR}/LteDlRsrpSinrStats.txt")
    buf   = load_buffer(f"{DATA_DIR}/RlcAmBufferSize.txt")
    sinr_t= load_sinr_time(f"{DATA_DIR}/MmWaveSinrTime.txt")
    sched = load_sched(f"{DATA_DIR}/EnbSchedAllocTraces.txt")

    # Build base features
    print("\n[2] Building base feature matrix (1s windows)...")
    df = build_full_features(e2, mac, rx, rsrp, buf,
                              sinr_t, sched, window=WINDOW)

    # Add sliding window stats
    print("\n[3] Sliding window statistics (60s / 300s)...")
    df = add_sliding_windows(df)

    # Add inter-slice correlations
    print("\n[4] Inter-slice correlation features...")
    df = add_inter_slice(df)

    # Add rate-of-change derivatives
    print("\n[5] Rate-of-change derivatives...")
    df = add_derivatives(df)

    # Add SLA labels
    print("\n[6] SLA violation labels...")
    df = add_labels(df)

    # Drop rows with all-zero features (empty windows)
    df = df.replace([np.inf, -np.inf], 0).fillna(0)
    df = df[df['active_ues'] > 0].reset_index(drop=True)

    print(f"\n[7] Final dataset:")
    print(f"    Rows:     {len(df)}")
    print(f"    Features: {len(df.columns)}")
    print(f"    SLA viol: {df['sla_violation'].mean()*100:.1f}%")

    # Stratified split
    print("\n[8] Stratified split...")
    train, val, test = stratified_split(df)

    # Save
    print("\n[9] Saving datasets...")
    df.to_parquet(f"{OUT_DIR}/features_full.parquet", index=False)
    train.to_parquet(f"{OUT_DIR}/train.parquet", index=False)
    val.to_parquet(f"{OUT_DIR}/val.parquet",   index=False)
    test.to_parquet(f"{OUT_DIR}/test.parquet",  index=False)

    # Also update main features.parquet for LSTM
    df.to_parquet(f"{OUT_DIR}/features.parquet", index=False)

    # File sizes
    full_mb = os.path.getsize(
        f"{OUT_DIR}/features_full.parquet")/1e6
    print(f"\n    features_full.parquet: {full_mb:.1f} MB")
    print(f"    train.parquet:         {len(train)} rows")
    print(f"    val.parquet:           {len(val)} rows")
    print(f"    test.parquet:          {len(test)} rows")

    elapsed = time.time() - t0
    print(f"\n    Processing time: {elapsed:.1f}s")

    print("\n" + "=" * 60)
    print("  TASK 1.3 COMPLETE ✅")
    print(f"  Features: {len(df.columns)} (target: 40-60)")
    print(f"  Rows:     {len(df)} (at 1s resolution)")
    print(f"  Dataset:  {full_mb:.1f} MB")
    print("=" * 60)

if __name__ == "__main__":
    main()
