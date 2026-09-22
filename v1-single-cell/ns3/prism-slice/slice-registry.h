/* PRISM slice registry: slice catalogue, UE->slice mapping, quotas, and per-slice KPI tracking
 * shared by the slice-aware MAC scheduler, the traffic applications and the scenario. */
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
    double bitsPerSymSum = 0;
    double bitsPerSymCnt = 0;
    double backlogBytesSum = 0;
    uint64_t slots = 0;
    double quota = 0;
    bool active = false;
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
    std::vector<double> quotaSym; // orchestrator quota, data symbols per slot
    double dataSymPerSlot = 12;
    double slotS = 0.00025;
    std::map<uint64_t, int> imsiToSlice;

    int SliceIndex(const std::string& name) const;
    int SliceOfImsi(uint64_t imsi) const;

    /* traffic hooks */
    uint64_t NextPacketId() { return ++m_lastId; }
    void OnTx(uint64_t id, int slice, uint32_t bytes);
    void OnRx(uint64_t id);

    /* scheduler hooks (per slot, per cell) */
    void OnSlot(const std::vector<double>& symAlloc,
                const std::vector<double>& retxSym,
                const std::vector<double>& unservedUes,
                const std::vector<double>& bitsPerSym,
                const std::vector<uint8_t>& hasBps,
                const std::vector<double>& backlogBytes);

    /* scenario: close window ending now; returns control KPIs as a JSON object string */
    std::string CloseWindow();
    /* after the run: final per-window evaluation records as JSON lines */
    std::string EvaluationJsonLines() const;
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
    };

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
};

} // namespace prism
} // namespace ns3

#endif
