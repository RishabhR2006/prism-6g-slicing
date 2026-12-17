/* PRISM slice registry: slice catalogue, UE->slice mapping, quotas, and per-slice KPI tracking
 * shared by the slice-aware MAC scheduler, the traffic applications and the scenario.
 *
 * v2 (multi-cell): each NR cell has its own slice-aware scheduler. The SLA of a slice is still
 * measured network-wide (windows.jsonl), while demand, backlog and link efficiency are also kept
 * per cell so the orchestrator can size each cell's quotas (QuotaSym(cell, slice)). A slice's
 * guaranteed bit rate is network-wide and split over the cells in proportion to where the slice's
 * UEs are served (SliceUeShare). With one cell every per-cell path reduces to the v1 behaviour. */
#ifndef PRISM_SLICE_REGISTRY_H
#define PRISM_SLICE_REGISTRY_H

#include <ns3/nstime.h>

#include <cstdint>
#include <map>
#include <string>
#include <unordered_map>
#include <vector>

namespace ns3
{
namespace prism
{

enum class Policy
{
    SHARED,      // unmodified ns-3 round-robin across all UEs (no slicing)
    STATIC,      // fixed per-slice share of symbols, no lending
    PRIORITY,    // strict 5QI priority, no guarantees
    ORCHESTRATED // guarantees -> delay-critical -> orchestrator quotas -> lending
};

struct SliceConfig
{
    std::string name;
    std::string type; // eMBB | URLLC | MIoT
    double gbrMbps;
    double latencyMs;
    double reliability;
    int priorityLevel; // 5QI priority level, lower = higher priority
    double maxShare;
    bool delayCritical;
    bool shared; // resourceSharingLevel SHARED -> may borrow idle symbols
    double staticShare;
    double minShare = 0.0; // access floor for connection-priority (mMTC) slices, rule R2a
    double designLatencyMs = 0.0; // stricter internal target the orchestrator provisions for
};

/* Per 100 ms window accounting for one slice. Tx-indexed fields are finalized one second later. */
struct SliceWindow
{
    double offeredBits = 0;    // generated in this window (tx)
    uint64_t sentPkts = 0;     // generated in this window (tx)
    uint64_t deliveredPkts = 0;
    uint64_t withinPdbPkts = 0;
    uint64_t withinDesignPkts = 0;
    uint64_t lostPkts = 0;
    std::map<uint32_t, uint32_t> delayHist; // 0.25 ms bins (sparse), tx-indexed
    double servedBits = 0;           // received in this window (rx)
    double staleBitsAtEnd = 0;       // queued past PDB at window end
    double symAlloc = 0;             // scheduler symbols (all cells), incl. HARQ retx
    double retxSym = 0;              // of which HARQ retransmissions
    double unservedUeSlots = 0;      // UE-slots with DL data but no DL symbols
    std::vector<float> frameDelays;  // video: generation -> last fragment received (ms), tx-indexed
    uint64_t framesSent = 0;
    uint64_t framesLost = 0;         // a fragment never arrived
    double bitsPerSymSum = 0;
    double bitsPerSymCnt = 0;
    double backlogBytesSum = 0;
    uint64_t slots = 0;
    double quota = 0;
    bool active = false;
    int mcsBackoff = -1; // URLLC slices: MCS back-off in effect during the window (v2.2 AI)
};

class SliceRegistry
{
  public:
    static SliceRegistry& Get();

    static constexpr double kWindowS = 0.1;
    static constexpr double kFinalizeS = 1.0;
    static constexpr double kHistBinMs = 0.25;
    static constexpr uint32_t kHistBins = 8000; // 2 s

    Policy policy = Policy::SHARED;
    std::vector<SliceConfig> slices;
    std::vector<bool> active;
    std::vector<double> quotaSym; // orchestrator quota, data symbols per slot (all cells)
    double dataSymPerSlot = 12;
    double slotS = 0.00025;
    std::map<uint64_t, int> imsiToSlice;

    /* multi-cell (v2) */
    uint32_t nCells = 1;
    bool perCellQuota = false;                   // set when the orchestrator sent per-cell quotas
    std::vector<std::vector<double>> quotaSymCell; // [cell][slice]
    // URLLC link protection chosen at run time by the orchestrator ("PARAM urllcMcsBackoff=v" in
    // the control line, v2.2 AI). -1 = no override: the scheduler's UrllcMcsBackoff attribute.
    int urllcMcsBackoffOverride = -1;
    int urllcMcsBackoffDefault = 4; // = the attribute (set from --urllcMcsBackoff)
    int UrllcMcsBackoff() const
    {
        return urllcMcsBackoffOverride >= 0 ? urllcMcsBackoffOverride : urllcMcsBackoffDefault;
    }
    double QuotaSym(uint32_t cell, int s) const
    {
        return perCellQuota && cell < quotaSymCell.size() ? quotaSymCell[cell][s] : quotaSym[s];
    }
    /* UE -> serving NR cell (index 0..nCells-1); unknown UEs count for cell 0 */
    void SetUeCell(uint64_t imsi, uint32_t cell);
    uint32_t CellOfImsi(uint64_t imsi) const;
    /* share of slice s's UEs served by `cell` (1 with a single cell or when the slice has no UEs) */
    double SliceUeShare(uint32_t cell, int s) const;
    uint64_t CellChanges() const { return m_cellChanges; }
    int UesInCell(uint32_t cell, int s) const;

    int SliceIndex(const std::string& name) const;
    int SliceOfImsi(uint64_t imsi) const;

    /* traffic hooks */
    uint64_t NextPacketId() { return ++m_lastId; }
    void OnTx(uint64_t id, int slice, uint32_t bytes, uint64_t imsi = 0, bool uplink = false,
              uint64_t frame = 0);
    /* Video frames: a frame of `fragments` packets is generated now; returns its id for OnTx.
     * Frame delay = time until the frame's last fragment arrives: the delay a video decoder sees.
     * Frame jitter (p99 - p50 of frame delays per window) is written to frames.jsonl. */
    uint64_t BeginFrame(int slice, uint32_t fragments);
    std::string FramesJsonLines() const;
    void OnRx(uint64_t id);

    /* Standards KPI measurement (kpi.json), per UE and direction, for the IMT-2020 / IMT-2030
     * evaluation profiles: packets generated in [kpiStartS, kpiEndS] count for latency and
     * reliability; bits received from kpiStartS on count for throughput. Delays are kept in
     * 10 us bins (the slice windows use 0.25 ms bins, too coarse for 0.1-1 ms targets). */
    bool kpiEnabled = false;
    double kpiStartS = 1.0;
    double kpiEndS = 1e9;
    static constexpr double kKpiBinMs = 0.01;
    static constexpr uint32_t kKpiBins = 5000; // 50 ms, larger delays go to the last bin
    double kpiGapS = 0.002;                    // record reception gaps longer than this
    std::string KpiJson() const;

    /* scheduler hooks (per slot, per cell) */
    void OnSlot(uint32_t cell,
                const std::vector<double>& symAlloc,
                const std::vector<double>& retxSym,
                const std::vector<double>& unservedUes,
                const std::vector<double>& bitsPerSym,
                const std::vector<uint8_t>& hasBps,
                const std::vector<double>& backlogBytes);

    /* scenario: close window ending now; returns control KPIs as a JSON object string */
    std::string CloseWindow();
    /* after the run: final per-window evaluation records as JSON lines */
    std::string EvaluationJsonLines() const;
    /* per-cell control records, one JSON line per closed window (multi-cell runs only) */
    std::string CellsJsonLines() const { return m_cellLines; }
    std::string TotalsJson(double durationS) const;

    double LastBitsPerSym(int s) const { return m_lastBps[s]; }
    /* Contract policer: token bucket in bits, refilled at the slice's GBR, depth one 100 ms window
     * (the unit the SLA is measured on), charged with every packet the slice's users generate.
     * True while the slice's recent offered traffic conforms to its contract. */
    bool WithinContract(int s);
    /* scheduler checks of WithinContract per slice and how many found the slice out of contract */
    uint64_t ContractChecks(int s) const { return m_contractChecks[s]; }
    uint64_t ContractBreaches(int s) const { return m_contractBreaches[s]; }
    void Init();

  private:
    struct PktRec
    {
        int slice;
        uint32_t bytes;
        int64_t txNs;
        uint32_t txWindow;
        uint64_t imsi = 0;
        bool uplink = false;
        bool kpi = false; // generated inside the KPI window
        uint64_t frame = 0;
    };
    struct FrameRec
    {
        int slice;
        uint32_t remaining;
        int64_t txNs;
        uint32_t txWindow;
    };
    std::unordered_map<uint64_t, FrameRec> m_frames;
    uint64_t m_lastFrame = 0;

    struct KpiUe
    {
        int slice = -1;
        uint64_t sent = 0;
        uint64_t delivered = 0;
        double rxBits = 0;
        double firstRxS = -1;
        double lastRxS = -1;
        std::map<uint32_t, uint64_t> hist; // 10 us bins, sparse
        std::vector<std::pair<double, double>> gaps;
    };
    std::map<std::pair<uint64_t, bool>, KpiUe> m_kpi; // (imsi, uplink)
    struct CellChange
    {
        double t;
        uint64_t imsi;
        uint32_t from;
        uint32_t to;
    };
    std::vector<CellChange> m_cellChangeLog;

    uint32_t WindowOf(int64_t ns) const;
    SliceWindow& Win(uint32_t w, int s);
    void FinalizeOlderThan(int64_t cutoffNs);

    uint64_t m_lastId = 0;
    std::unordered_map<uint64_t, PktRec> m_inflight;
    std::vector<std::vector<SliceWindow>> m_windows; // [window][slice]
    std::vector<double> m_lastBps;
    std::vector<double> m_contractTokens;   // bits
    std::vector<int64_t> m_contractLastNs;  // last bucket update
    std::vector<uint64_t> m_contractChecks, m_contractBreaches;
    void RefillContract(int s, int64_t nowNs);
    std::vector<std::vector<uint64_t>> m_totalHist;
    std::vector<double> m_totOffered, m_totServed;
    std::vector<uint64_t> m_totSent, m_totWithin, m_totWithinDesign, m_totLost, m_totDelivered;
    uint32_t m_closed = 0;

    /* per-cell accumulators of the current control window (multi-cell) */
    struct CellAcc
    {
        double offeredBits = 0;
        double backlogBytesSum = 0;
        double symAlloc = 0;
        double bitsPerSymSum = 0;
        double bitsPerSymCnt = 0;
        uint64_t slots = 0;
    };
    std::vector<std::vector<CellAcc>> m_cellAcc; // [cell][slice]
    std::vector<std::vector<double>> m_lastBpsCell;
    std::map<uint64_t, uint32_t> m_imsiCell;
    std::vector<std::vector<int>> m_ueCount; // [cell][slice]
    std::vector<int> m_ueTotal;              // [slice]
    uint64_t m_cellChanges = 0;
    std::string m_cellLines;
};

} // namespace prism
} // namespace ns3

#endif
