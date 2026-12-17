#include "slice-registry.h"

#include <ns3/simulator.h>

#include <algorithm>
#include <cmath>
#include <iomanip>
#include <sstream>

namespace ns3
{
namespace prism
{

namespace
{
std::string
J(double v)
{
    if (!std::isfinite(v))
    {
        return "0";
    }
    std::ostringstream o;
    o << std::setprecision(10) << v;
    return o.str();
}

double
PercentileMs(const std::map<uint32_t, uint32_t>& h, double p)
{
    uint64_t tot = 0;
    for (auto& kv : h)
    {
        tot += kv.second;
    }
    if (tot == 0)
    {
        return 0.0;
    }
    uint64_t target = static_cast<uint64_t>(std::ceil(p / 100.0 * tot));
    uint64_t c = 0;
    for (auto& kv : h)
    {
        c += kv.second;
        if (c >= target)
        {
            return (kv.first + 1) * SliceRegistry::kHistBinMs;
        }
    }
    return h.rbegin()->first * SliceRegistry::kHistBinMs;
}

double
PercentileMsVec(const std::vector<uint64_t>& h, double p)
{
    uint64_t tot = 0;
    for (auto v : h)
    {
        tot += v;
    }
    if (tot == 0)
    {
        return 0.0;
    }
    uint64_t target = static_cast<uint64_t>(std::ceil(p / 100.0 * tot));
    uint64_t c = 0;
    for (size_t i = 0; i < h.size(); ++i)
    {
        c += h[i];
        if (c >= target)
        {
            return (i + 1) * SliceRegistry::kHistBinMs;
        }
    }
    return h.size() * SliceRegistry::kHistBinMs;
}
} // namespace

SliceRegistry&
SliceRegistry::Get()
{
    static SliceRegistry r;
    return r;
}

void
SliceRegistry::Init()
{
    size_t n = slices.size();
    active.assign(n, false);
    quotaSym.assign(n, 0.0);
    m_lastBps.assign(n, 0.0);
    m_totalHist.assign(n, std::vector<uint64_t>(kHistBins + 1, 0));
    m_totOffered.assign(n, 0);
    m_totServed.assign(n, 0);
    m_totSent.assign(n, 0);
    m_totWithin.assign(n, 0);
    m_totWithinDesign.assign(n, 0);
    m_totLost.assign(n, 0);
    m_totDelivered.assign(n, 0);
    m_contractTokens.assign(n, 0.0);
    m_contractLastNs.assign(n, 0);
    m_contractChecks.assign(n, 0);
    m_contractBreaches.assign(n, 0);
    for (size_t s = 0; s < n; ++s)
    {
        m_contractTokens[s] = slices[s].gbrMbps * 1e6 * kWindowS; // start with a full bucket
    }
    // multi-cell state (nCells must be set before Init)
    if (nCells < 1)
    {
        nCells = 1;
    }
    quotaSymCell.assign(nCells, std::vector<double>(n, 0.0));
    m_cellAcc.assign(nCells, std::vector<CellAcc>(n));
    m_lastBpsCell.assign(nCells, std::vector<double>(n, 0.0));
    m_ueCount.assign(nCells, std::vector<int>(n, 0));
    m_ueTotal.assign(n, 0);
    m_imsiCell.clear();
    m_cellChanges = 0;
    m_cellLines.clear();
    m_kpi.clear();
    m_cellChangeLog.clear();
    m_frames.clear();
    m_lastFrame = 0;
}

uint64_t
SliceRegistry::BeginFrame(int slice, uint32_t fragments)
{
    int64_t now = Simulator::Now().GetNanoSeconds();
    uint32_t w = WindowOf(now);
    uint64_t id = ++m_lastFrame;
    m_frames[id] = FrameRec{slice, fragments, now, w};
    Win(w, slice).framesSent++;
    return id;
}

std::string
SliceRegistry::FramesJsonLines() const
{
    // one line per final window with video frames, then {"summary": ...} over the whole run
    auto pct = [](std::vector<float> v, double p) {
        if (v.empty())
        {
            return 0.0;
        }
        std::sort(v.begin(), v.end());
        size_t i = static_cast<size_t>(std::ceil(p / 100.0 * v.size())) - 1;
        return static_cast<double>(v[std::min(i, v.size() - 1)]);
    };
    std::ostringstream o;
    o << std::setprecision(6);
    uint32_t last = m_closed > 10 ? m_closed - 10 : 0;
    std::vector<std::vector<float>> all(slices.size());
    std::vector<uint64_t> sent(slices.size(), 0), lost(slices.size(), 0);
    std::vector<uint64_t> winTot(slices.size(), 0);
    for (uint32_t w = 0; w < last && w < m_windows.size(); ++w)
    {
        bool any = false;
        std::ostringstream line;
        line << "{\"t_s\":" << (w + 1) * kWindowS;
        for (size_t s = 0; s < slices.size(); ++s)
        {
            const SliceWindow& sw = m_windows[w][s];
            if (sw.framesSent == 0)
            {
                continue;
            }
            double p50 = pct(sw.frameDelays, 50), p99 = pct(sw.frameDelays, 99);
            line << ",\"" << slices[s].name << "\":{\"frames\":" << sw.framesSent
                 << ",\"complete\":" << sw.frameDelays.size() << ",\"lost\":" << sw.framesLost
                 << ",\"p50_ms\":" << p50 << ",\"p99_ms\":" << p99 << ",\"jitter_ms\":" << p99 - p50 << "}";
            all[s].insert(all[s].end(), sw.frameDelays.begin(), sw.frameDelays.end());
            sent[s] += sw.framesSent;
            lost[s] += sw.framesLost;
            winTot[s]++;
            any = true;
        }
        if (any)
        {
            o << line.str() << "}\n";
        }
    }
    o << "{\"summary\":{";
    bool first = true;
    for (size_t s = 0; s < slices.size(); ++s)
    {
        if (sent[s] == 0)
        {
            continue;
        }
        o << (first ? "" : ",") << "\"" << slices[s].name << "\":{\"frames\":" << sent[s]
          << ",\"complete\":" << all[s].size() << ",\"lost\":" << lost[s] << ",\"p50_ms\":" << pct(all[s], 50)
          << ",\"p99_ms\":" << pct(all[s], 99) << ",\"windows\":" << winTot[s] << "}";
        first = false;
    }
    o << "}}\n";
    return o.str();
}

void
SliceRegistry::SetUeCell(uint64_t imsi, uint32_t cell)
{
    if (cell >= nCells || m_ueCount.size() != nCells)
    {
        return;
    }
    int s = SliceOfImsi(imsi);
    auto it = m_imsiCell.find(imsi);
    if (it == m_imsiCell.end())
    {
        m_imsiCell[imsi] = cell;
        if (s >= 0)
        {
            m_ueCount[cell][s]++;
            m_ueTotal[s]++;
        }
        return;
    }
    if (it->second == cell)
    {
        return;
    }
    if (s >= 0)
    {
        m_ueCount[it->second][s]--;
        m_ueCount[cell][s]++;
    }
    m_cellChangeLog.push_back({Simulator::Now().GetSeconds(), imsi, it->second, cell});
    it->second = cell;
    m_cellChanges++;
}

uint32_t
SliceRegistry::CellOfImsi(uint64_t imsi) const
{
    auto it = m_imsiCell.find(imsi);
    return it == m_imsiCell.end() ? 0 : it->second;
}

double
SliceRegistry::SliceUeShare(uint32_t cell, int s) const
{
    if (nCells <= 1)
    {
        return 1.0;
    }
    if (s < 0 || s >= static_cast<int>(m_ueTotal.size()) || m_ueTotal[s] == 0 || cell >= m_ueCount.size())
    {
        return 1.0 / nCells;
    }
    return static_cast<double>(m_ueCount[cell][s]) / m_ueTotal[s];
}

int
SliceRegistry::UesInCell(uint32_t cell, int s) const
{
    if (cell >= m_ueCount.size() || s < 0 || s >= static_cast<int>(m_ueCount[cell].size()))
    {
        return 0;
    }
    return m_ueCount[cell][s];
}

void
SliceRegistry::RefillContract(int s, int64_t nowNs)
{
    double cap = slices[s].gbrMbps * 1e6 * kWindowS;
    double dt = (nowNs - m_contractLastNs[s]) / 1e9;
    if (dt > 0)
    {
        m_contractTokens[s] = std::min(cap, m_contractTokens[s] + slices[s].gbrMbps * 1e6 * dt);
        m_contractLastNs[s] = nowNs;
    }
}

bool
SliceRegistry::WithinContract(int s)
{
    if (s < 0 || s >= static_cast<int>(slices.size()))
    {
        return false;
    }
    RefillContract(s, Simulator::Now().GetNanoSeconds());
    bool ok = m_contractTokens[s] >= 0.0;
    m_contractChecks[s]++;
    m_contractBreaches[s] += ok ? 0 : 1;
    return ok;
}

int
SliceRegistry::SliceIndex(const std::string& name) const
{
    for (size_t i = 0; i < slices.size(); ++i)
    {
        if (slices[i].name == name)
        {
            return static_cast<int>(i);
        }
    }
    return -1;
}

int
SliceRegistry::SliceOfImsi(uint64_t imsi) const
{
    auto it = imsiToSlice.find(imsi);
    return it == imsiToSlice.end() ? -1 : it->second;
}

uint32_t
SliceRegistry::WindowOf(int64_t ns) const
{
    return static_cast<uint32_t>(ns / static_cast<int64_t>(kWindowS * 1e9));
}

SliceWindow&
SliceRegistry::Win(uint32_t w, int s)
{
    while (m_windows.size() <= w)
    {
        m_windows.emplace_back(slices.size());
    }
    return m_windows[w][s];
}

void
SliceRegistry::OnTx(uint64_t id, int slice, uint32_t bytes, uint64_t imsi, bool uplink, uint64_t frame)
{
    int64_t now = Simulator::Now().GetNanoSeconds();
    uint32_t w = WindowOf(now);
    PktRec rec{slice, bytes, now, w};
    rec.imsi = imsi;
    rec.frame = frame;
    rec.uplink = uplink;
    if (kpiEnabled)
    {
        double t = now / 1e9;
        rec.kpi = t >= kpiStartS && t <= kpiEndS;
        if (rec.kpi)
        {
            auto& k = m_kpi[{imsi, uplink}];
            k.slice = slice;
            k.sent++;
        }
    }
    m_inflight[id] = rec;
    auto& win = Win(w, slice);
    win.offeredBits += bytes * 8.0;
    win.sentPkts++;
    m_totOffered[slice] += bytes * 8.0;
    if (!m_cellAcc.empty())
    {
        uint32_t c = std::min<uint32_t>(CellOfImsi(imsi), static_cast<uint32_t>(m_cellAcc.size() - 1));
        m_cellAcc[c][slice].offeredBits += bytes * 8.0;
    }
    RefillContract(slice, now);
    // floor at -cap: a long breach must not take unbounded time to become conformant again
    double cap = slices[slice].gbrMbps * 1e6 * kWindowS;
    m_contractTokens[slice] = std::max(-cap, m_contractTokens[slice] - bytes * 8.0);
}

void
SliceRegistry::OnRx(uint64_t id)
{
    auto it = m_inflight.find(id);
    if (it == m_inflight.end())
    {
        return; // duplicate or already finalized as lost
    }
    const PktRec& p = it->second;
    int64_t now = Simulator::Now().GetNanoSeconds();
    double delayMs = (now - p.txNs) / 1e6;
    if (p.frame)
    {
        auto f = m_frames.find(p.frame);
        if (f != m_frames.end() && --f->second.remaining == 0)
        {
            Win(f->second.txWindow, f->second.slice)
                .frameDelays.push_back(static_cast<float>((now - f->second.txNs) / 1e6));
            m_frames.erase(f);
        }
    }
    if (kpiEnabled)
    {
        double t = now / 1e9;
        auto& k = m_kpi[{p.imsi, p.uplink}];
        k.slice = p.slice;
        if (p.kpi)
        {
            k.delivered++;
            k.hist[std::min<uint32_t>(static_cast<uint32_t>(delayMs / kKpiBinMs), kKpiBins)]++;
        }
        if (t >= kpiStartS)
        {
            k.rxBits += p.bytes * 8.0;
            if (k.firstRxS < 0)
            {
                k.firstRxS = t;
            }
            if (k.lastRxS >= 0 && t - k.lastRxS > kpiGapS && k.gaps.size() < 5000)
            {
                k.gaps.emplace_back(k.lastRxS, t);
            }
            k.lastRxS = t;
        }
    }
    uint32_t bin = std::min<uint32_t>(static_cast<uint32_t>(delayMs / kHistBinMs), kHistBins);
    auto& txw = Win(p.txWindow, p.slice);
    txw.deliveredPkts++;
    txw.delayHist[bin]++;
    if (delayMs <= slices[p.slice].latencyMs)
    {
        txw.withinPdbPkts++;
        m_totWithin[p.slice]++;
    }
    if (delayMs <= slices[p.slice].designLatencyMs)
    {
        txw.withinDesignPkts++;
        m_totWithinDesign[p.slice]++;
    }
    Win(WindowOf(now), p.slice).servedBits += p.bytes * 8.0;
    m_totServed[p.slice] += p.bytes * 8.0;
    m_totalHist[p.slice][bin]++;
    m_totDelivered[p.slice]++;
    m_totSent[p.slice]++;
    m_inflight.erase(it);
}

void
SliceRegistry::FinalizeOlderThan(int64_t cutoffNs)
{
    for (auto f = m_frames.begin(); f != m_frames.end();)
    {
        if (f->second.txNs < cutoffNs)
        {
            Win(f->second.txWindow, f->second.slice).framesLost++;
            f = m_frames.erase(f);
        }
        else
        {
            ++f;
        }
    }
    for (auto it = m_inflight.begin(); it != m_inflight.end();)
    {
        if (it->second.txNs < cutoffNs)
        {
            Win(it->second.txWindow, it->second.slice).lostPkts++;
            m_totLost[it->second.slice]++;
            m_totSent[it->second.slice]++;
            it = m_inflight.erase(it);
        }
        else
        {
            ++it;
        }
    }
}

void
SliceRegistry::OnSlot(uint32_t cell,
                      const std::vector<double>& symAlloc,
                      const std::vector<double>& retxSym,
                      const std::vector<double>& unservedUes,
                      const std::vector<double>& bitsPerSym,
                      const std::vector<uint8_t>& hasBps,
                      const std::vector<double>& backlogBytes)
{
    uint32_t w = WindowOf(Simulator::Now().GetNanoSeconds());
    for (size_t s = 0; s < slices.size(); ++s)
    {
        auto& win = Win(w, static_cast<int>(s));
        win.symAlloc += symAlloc[s];
        win.retxSym += retxSym[s];
        win.unservedUeSlots += unservedUes[s];
        if (hasBps[s])
        {
            win.bitsPerSymSum += bitsPerSym[s];
            win.bitsPerSymCnt += 1;
            m_lastBps[s] = bitsPerSym[s];
        }
        win.backlogBytesSum += backlogBytes[s];
        win.slots++;
    }
    if (cell < m_cellAcc.size())
    {
        for (size_t s = 0; s < slices.size(); ++s)
        {
            auto& a = m_cellAcc[cell][s];
            a.symAlloc += symAlloc[s];
            a.backlogBytesSum += backlogBytes[s];
            a.slots++;
            if (hasBps[s])
            {
                a.bitsPerSymSum += bitsPerSym[s];
                a.bitsPerSymCnt += 1;
                m_lastBpsCell[cell][s] = bitsPerSym[s];
            }
        }
    }
}

std::string
SliceRegistry::CloseWindow()
{
    int64_t now = Simulator::Now().GetNanoSeconds();
    uint32_t w = m_closed;
    size_t n = slices.size();
    Win(w, 0); // ensure exists

    std::vector<double> stale(n, 0.0);
    std::vector<uint64_t> lateInflight(n, 0), lateInflightDesign(n, 0);
    for (auto& kv : m_inflight)
    {
        const PktRec& p = kv.second;
        double ageMs = (now - p.txNs) / 1e6;
        if (ageMs > slices[p.slice].latencyMs)
        {
            stale[p.slice] += p.bytes * 8.0;
            if (p.txWindow == w)
            {
                lateInflight[p.slice]++;
            }
        }
        if (ageMs > slices[p.slice].designLatencyMs && p.txWindow == w)
        {
            lateInflightDesign[p.slice]++;
        }
    }
    FinalizeOlderThan(now - static_cast<int64_t>(kFinalizeS * 1e9));

    std::ostringstream o;
    o << "{\"t\":" << J(now / 1e9) << ",\"kpis\":{";
    for (size_t s = 0; s < n; ++s)
    {
        auto& win = Win(w, static_cast<int>(s));
        const auto& c = slices[s];
        win.staleBitsAtEnd = stale[s];
        win.quota = quotaSym[s];
        win.active = active[s];
        win.mcsBackoff = c.type == "URLLC" ? UrllcMcsBackoff() : -1;
        double gbrBits = c.gbrMbps * 1e6 * kWindowS;
        bool tputOk = stale[s] <= 0.0 || win.servedBits >= 0.95 * gbrBits;
        uint64_t late = (win.deliveredPkts - win.withinPdbPkts) + lateInflight[s];
        double delayOk = (win.withinPdbPkts + late) > 0
                             ? static_cast<double>(win.withinPdbPkts) / (win.withinPdbPkts + late)
                             : 1.0;
        uint64_t lateD = (win.deliveredPkts - win.withinDesignPkts) + lateInflightDesign[s];
        double designOk = (win.withinDesignPkts + lateD) > 0
                              ? static_cast<double>(win.withinDesignPkts) / (win.withinDesignPkts + lateD)
                              : 1.0;
        double loss = 0.0;
        if (w >= 10)
        {
            auto& old = Win(w - 10, static_cast<int>(s));
            loss = old.sentPkts ? static_cast<double>(old.lostPkts) / old.sentPkts : 0.0;
        }
        double bps = win.bitsPerSymCnt > 0 ? win.bitsPerSymSum / win.bitsPerSymCnt : m_lastBps[s];
        // Bits actually carried per allocated symbol. Under TDMA one user owns a whole symbol,
        // so a delay-critical slice sending small control packets carries far fewer bits per
        // symbol than its MCS implies. Sizing such a slice on the MCS figure under-allocates
        // it, and the shortfall is only made up by the scheduler lending idle symbols later in
        // the slot - which costs a slot and pushes packets past a 1 ms budget.
        double achievedBps = win.symAlloc > 0.0 ? win.servedBits / win.symAlloc : 0.0;
        double backlogBits = win.slots ? win.backlogBytesSum / win.slots * 8.0 : 0.0;
        o << (s ? "," : "") << "\"" << c.name << "\":{\"demand_bps\":" << J(win.offeredBits / kWindowS)
          << ",\"backlog_bits\":" << J(backlogBits) << ",\"bits_per_prb\":" << J(bps)
          << ",\"achieved_bits_per_prb\":" << J(achievedBps)
          << ",\"delay_ok_frac\":" << J(delayOk) << ",\"delay_ok_frac_design\":" << J(designOk)
          << ",\"design_latency_ms\":" << J(c.designLatencyMs)
          << ",\"tput_ok\":" << (tputOk ? "true" : "false")
          << ",\"loss_rate\":" << J(loss)
          // v2.2 AI inputs: the same window figures windows.jsonl records, available online
          << ",\"served_bps\":" << J(win.servedBits / kWindowS)
          << ",\"sym_share\":" << J(win.slots ? win.symAlloc / win.slots / dataSymPerSlot : 0.0)
          << ",\"retx_sym_share\":" << J(win.slots ? win.retxSym / win.slots / dataSymPerSlot : 0.0)
          << ",\"unserved_ue_slots_per_slot\":" << J(win.slots ? win.unservedUeSlots / win.slots : 0.0)
          << ",\"in_contract\":" << (win.offeredBits <= gbrBits ? "true" : "false");
        if (c.type == "URLLC")
        {
            o << ",\"mcs_backoff\":" << win.mcsBackoff;
        }
        o << "}";
    }
    o << "}";
    if (nCells > 1 && m_cellAcc.size() == nCells)
    {
        // per-cell control KPIs (orchestrator) and per-cell record (cells.jsonl)
        std::ostringstream rec;
        rec << "{\"t_s\":" << J(now / 1e9) << ",\"cells\":[";
        o << ",\"cells\":[";
        for (uint32_t c = 0; c < nCells; ++c)
        {
            o << (c ? "," : "") << "{";
            rec << (c ? "," : "") << "{";
            for (size_t s = 0; s < n; ++s)
            {
                const auto& a = m_cellAcc[c][s];
                double bpsC = a.bitsPerSymCnt > 0 ? a.bitsPerSymSum / a.bitsPerSymCnt
                                                  : (m_lastBpsCell[c][s] > 0 ? m_lastBpsCell[c][s] : m_lastBps[s]);
                double backlogC = a.slots ? a.backlogBytesSum / a.slots * 8.0 : 0.0;
                o << (s ? "," : "") << "\"" << slices[s].name << "\":{\"demand_bps\":"
                  << J(a.offeredBits / kWindowS) << ",\"backlog_bits\":" << J(backlogC)
                  << ",\"bits_per_prb\":" << J(bpsC) << ",\"ues\":" << m_ueCount[c][s] << "}";
                rec << (s ? "," : "") << "\"" << slices[s].name << "\":{\"offered_mbps\":"
                    << J(a.offeredBits / kWindowS / 1e6) << ",\"sym_share\":"
                    << J(a.slots ? a.symAlloc / a.slots / dataSymPerSlot : 0.0)
                    << ",\"quota\":" << J(QuotaSym(c, static_cast<int>(s)))
                    << ",\"backlog_kb\":" << J(backlogC / 8.0 / 1024.0) << ",\"ues\":" << m_ueCount[c][s]
                    << "}";
            }
            o << "}";
            rec << "}";
        }
        o << "]";
        rec << "]}\n";
        m_cellLines += rec.str();
    }
    o << "}";
    for (auto& cellAcc : m_cellAcc)
    {
        std::fill(cellAcc.begin(), cellAcc.end(), CellAcc());
    }
    m_closed++;
    return o.str();
}

std::string
SliceRegistry::EvaluationJsonLines() const
{
    std::ostringstream o;
    // windows closer than kFinalizeS to the end are not final: skip them
    uint32_t last = m_closed > 10 ? m_closed - 10 : 0;
    for (uint32_t w = 0; w < last && w < m_windows.size(); ++w)
    {
        o << "{\"t_s\":" << J((w + 1) * kWindowS);
        for (size_t s = 0; s < slices.size(); ++s)
        {
            const auto& win = m_windows[w][s];
            const auto& c = slices[s];
            double gbrBits = c.gbrMbps * 1e6 * kWindowS;
            bool inContract = win.offeredBits <= gbrBits;
            bool tputOk = win.staleBitsAtEnd <= 0.0 || win.servedBits >= 0.95 * gbrBits;
            double loss = win.sentPkts ? static_cast<double>(win.lostPkts) / win.sentPkts : 0.0;
            double p50 = PercentileMs(win.delayHist, 50);
            double p95 = PercentileMs(win.delayHist, 95);
            double p99 = PercentileMs(win.delayHist, 99);
            double withinPdb;
            bool latOk;
            if (c.type == "URLLC")
            {
                withinPdb = win.sentPkts ? static_cast<double>(win.withinPdbPkts) / win.sentPkts : 1.0;
                latOk = withinPdb >= c.reliability;
            }
            else
            {
                withinPdb = win.deliveredPkts
                                ? static_cast<double>(win.withinPdbPkts) / win.deliveredPkts
                                : 1.0;
                latOk = p95 <= c.latencyMs || !inContract;
            }
            bool relOk = loss <= (1.0 - c.reliability) + 1e-12 || (c.type != "URLLC" && !inContract);
            bool act = win.active && (win.offeredBits > 0 || win.backlogBytesSum > 0);
            o << ",\"" << c.name << "\":{\"active\":" << (act ? "true" : "false")
              << ",\"offered_mbps\":" << J(win.offeredBits / kWindowS / 1e6)
              << ",\"served_mbps\":" << J(win.servedBits / kWindowS / 1e6) << ",\"p50_ms\":" << J(p50)
              << ",\"p95_ms\":" << J(p95) << ",\"p99_ms\":" << J(p99)
              << ",\"jitter_p99_p50_ms\":" << J(p99 - p50) << ",\"within_pdb\":" << J(withinPdb)
              << ",\"within_design\":"
              << J(win.sentPkts ? static_cast<double>(win.withinDesignPkts) / win.sentPkts : 1.0)
              << ",\"loss\":" << J(loss) << ",\"tput_ok\":" << (tputOk ? "true" : "false")
              << ",\"lat_ok\":" << (latOk ? "true" : "false")
              << ",\"rel_ok\":" << (relOk ? "true" : "false")
              << ",\"in_contract\":" << (inContract ? "true" : "false")
              << ",\"quota\":" << J(win.quota)
              << ",\"sym_share\":" << J(win.slots ? win.symAlloc / win.slots / dataSymPerSlot : 0.0)
              << ",\"retx_sym_share\":" << J(win.slots ? win.retxSym / win.slots / dataSymPerSlot : 0.0)
              << ",\"unserved_ue_slots_per_slot\":" << J(win.slots ? win.unservedUeSlots / win.slots : 0.0)
              << ",\"bits_per_sym\":"
              << J(win.bitsPerSymCnt ? win.bitsPerSymSum / win.bitsPerSymCnt : 0.0);
            if (c.type == "URLLC")
            {
                o << ",\"mcs_backoff\":" << win.mcsBackoff;
            }
            o << "}";
        }
        o << "}\n";
    }
    return o.str();
}

std::string
SliceRegistry::TotalsJson(double durationS) const
{
    std::ostringstream o;
    o << "{";
    for (size_t s = 0; s < slices.size(); ++s)
    {
        uint64_t finalSent = m_totDelivered[s] + m_totLost[s];
        o << (s ? "," : "") << "\"" << slices[s].name << "\":{"
          << "\"offered_mbps\":" << J(m_totOffered[s] / durationS / 1e6)
          << ",\"served_mbps\":" << J(m_totServed[s] / durationS / 1e6)
          << ",\"p50_ms\":" << J(PercentileMsVec(m_totalHist[s], 50))
          << ",\"p95_ms\":" << J(PercentileMsVec(m_totalHist[s], 95))
          << ",\"p99_ms\":" << J(PercentileMsVec(m_totalHist[s], 99))
          << ",\"p99999_ms\":" << J(PercentileMsVec(m_totalHist[s], 99.999))
          << ",\"jitter_p99_p50_ms\":"
          << J(PercentileMsVec(m_totalHist[s], 99) - PercentileMsVec(m_totalHist[s], 50))
          << ",\"frac_within_pdb_incl_drops\":"
          << J(finalSent ? static_cast<double>(m_totWithin[s]) / finalSent : 1.0)
          << ",\"design_latency_ms\":" << J(slices[s].designLatencyMs)
          << ",\"frac_within_design_incl_drops\":"
          << J(finalSent ? static_cast<double>(m_totWithinDesign[s]) / finalSent : 1.0)
          << ",\"loss_rate\":" << J(finalSent ? static_cast<double>(m_totLost[s]) / finalSent : 0.0)
          << ",\"packets_delivered\":" << m_totDelivered[s] << ",\"packets_lost\":" << m_totLost[s]
          << ",\"delay_hist_quarter_ms_first_400\":[";
        for (size_t b = 0; b < 400; ++b)
        {
            o << (b ? "," : "") << m_totalHist[s][b];
        }
        o << "]}";
    }
    o << "}";
    return o.str();
}

std::string
SliceRegistry::KpiJson() const
{
    std::ostringstream o;
    o << std::setprecision(10);
    o << "{\"kpiStartS\":" << kpiStartS << ",\"kpiEndS\":" << kpiEndS << ",\"binMs\":" << kKpiBinMs
      << ",\"overflowBin\":" << kKpiBins << ",\"gapThresholdS\":" << kpiGapS << ",\"ues\":[";
    bool first = true;
    for (auto& kv : m_kpi)
    {
        const KpiUe& k = kv.second;
        o << (first ? "" : ",") << "{\"imsi\":" << kv.first.first << ",\"dir\":\""
          << (kv.first.second ? "ul" : "dl") << "\",\"slice\":\""
          << (k.slice >= 0 ? slices[k.slice].name : std::string("unclassified")) << "\",\"cellAtEnd\":"
          << CellOfImsi(kv.first.first) << ",\"sent\":" << k.sent << ",\"delivered\":" << k.delivered
          << ",\"rxBits\":" << k.rxBits << ",\"firstRxS\":" << k.firstRxS << ",\"lastRxS\":" << k.lastRxS
          << ",\"hist\":{";
        bool fh = true;
        for (auto& h : k.hist)
        {
            o << (fh ? "" : ",") << "\"" << h.first << "\":" << h.second;
            fh = false;
        }
        o << "},\"gaps\":[";
        for (size_t g = 0; g < k.gaps.size(); ++g)
        {
            o << (g ? "," : "") << "[" << k.gaps[g].first << "," << k.gaps[g].second << "]";
        }
        o << "]}";
        first = false;
    }
    o << "],\"cellChanges\":[";
    for (size_t i = 0; i < m_cellChangeLog.size(); ++i)
    {
        const auto& c = m_cellChangeLog[i];
        o << (i ? "," : "") << "[" << c.t << "," << c.imsi << "," << c.from << "," << c.to << "]";
    }
    o << "]}";
    return o.str();
}

} // namespace prism
} // namespace ns3
