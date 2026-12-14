/* -*-  Mode: C++; c-file-style: "gnu"; indent-tabs-mode:nil; -*- */
/*
 *   Copyright (c) 2011 Centre Tecnologic de Telecomunicacions de Catalunya (CTTC)
 *   Copyright (c) 2015, NYU WIRELESS, Tandon School of Engineering, New York University
 *
 *   This program is free software; you can redistribute it and/or modify
 *   it under the terms of the GNU General Public License version 2 as
 *   published by the Free Software Foundation;
 *
 *   This program is distributed in the hope that it will be useful,
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 *   GNU General Public License for more details.
 *
 *   You should have received a copy of the GNU General Public License
 *   along with this program; if not, write to the Free Software
 *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
 *
 *   Author: Marco Miozzo <marco.miozzo@cttc.es>
 *           Nicola Baldo  <nbaldo@cttc.es>
 *
 *   Modified by: Marco Mezzavilla < mezzavilla@nyu.edu>
 *                         Sourjya Dutta <sdutta@nyu.edu>
 *                         Russell Ford <russell.ford@nyu.edu>
 *                         Menglei Zhang <menglei@nyu.edu>
 */

#include "slice-aware-mac-scheduler.h"

#include "slice-registry.h"

#include <ns3/uinteger.h>

#include <algorithm>

#include <ns3/mmwave-mac-pdu-header.h>
#include <ns3/mmwave-mac-pdu-tag.h>
#include <ns3/mmwave-spectrum-value-helper.h>

#include <ns3/abort.h>
#include <ns3/boolean.h>
#include <ns3/log.h>
#include <ns3/lte-common.h>

#include <cmath>
#include <stdlib.h> /* abs */

namespace ns3
{

namespace mmwave
{

NS_LOG_COMPONENT_DEFINE("SliceAwareMacScheduler");

NS_OBJECT_ENSURE_REGISTERED(SliceAwareMacScheduler);

class SliceAwareMacCschedSapProvider : public MmWaveMacCschedSapProvider
{
  public:
    SliceAwareMacCschedSapProvider(SliceAwareMacScheduler* scheduler);

    // inherited from MmWaveMacCschedSapProvider
    virtual void CschedCellConfigReq(
        const struct MmWaveMacCschedSapProvider::CschedCellConfigReqParameters& params);
    virtual void CschedUeConfigReq(
        const struct MmWaveMacCschedSapProvider::CschedUeConfigReqParameters& params);
    virtual void CschedLcConfigReq(
        const struct MmWaveMacCschedSapProvider::CschedLcConfigReqParameters& params);
    virtual void CschedLcReleaseReq(
        const struct MmWaveMacCschedSapProvider::CschedLcReleaseReqParameters& params);
    virtual void CschedUeReleaseReq(
        const struct MmWaveMacCschedSapProvider::CschedUeReleaseReqParameters& params);

  private:
    SliceAwareMacCschedSapProvider();
    SliceAwareMacScheduler* m_scheduler;
};

SliceAwareMacCschedSapProvider::SliceAwareMacCschedSapProvider()
{
}

SliceAwareMacCschedSapProvider::SliceAwareMacCschedSapProvider(
    SliceAwareMacScheduler* scheduler)
    : m_scheduler(scheduler)
{
}

void
SliceAwareMacCschedSapProvider::CschedCellConfigReq(
    const struct MmWaveMacCschedSapProvider::CschedCellConfigReqParameters& params)
{
    m_scheduler->DoCschedCellConfigReq(params);
}

void
SliceAwareMacCschedSapProvider::CschedUeConfigReq(
    const struct MmWaveMacCschedSapProvider::CschedUeConfigReqParameters& params)
{
    m_scheduler->DoCschedUeConfigReq(params);
}

void
SliceAwareMacCschedSapProvider::CschedLcConfigReq(
    const struct MmWaveMacCschedSapProvider::CschedLcConfigReqParameters& params)
{
    m_scheduler->DoCschedLcConfigReq(params);
}

void
SliceAwareMacCschedSapProvider::CschedLcReleaseReq(
    const struct MmWaveMacCschedSapProvider::CschedLcReleaseReqParameters& params)
{
    m_scheduler->DoCschedLcReleaseReq(params);
}

void
SliceAwareMacCschedSapProvider::CschedUeReleaseReq(
    const struct MmWaveMacCschedSapProvider::CschedUeReleaseReqParameters& params)
{
    m_scheduler->DoCschedUeReleaseReq(params);
}

class SliceAwareMacSchedSapProvider : public MmWaveMacSchedSapProvider
{
  public:
    SliceAwareMacSchedSapProvider(SliceAwareMacScheduler* sched);

    virtual void SchedDlRlcBufferReq(
        const struct MmWaveMacSchedSapProvider::SchedDlRlcBufferReqParameters& params);
    virtual void SchedTriggerReq(
        const struct MmWaveMacSchedSapProvider::SchedTriggerReqParameters& params);
    virtual void SchedDlCqiInfoReq(
        const struct MmWaveMacSchedSapProvider::SchedDlCqiInfoReqParameters& params);
    virtual void SchedUlCqiInfoReq(
        const struct MmWaveMacSchedSapProvider::SchedUlCqiInfoReqParameters& params);
    virtual void SchedUlMacCtrlInfoReq(
        const struct MmWaveMacSchedSapProvider::SchedUlMacCtrlInfoReqParameters& params);
    virtual void SchedSetMcs(int mcs);

  private:
    SliceAwareMacSchedSapProvider();
    SliceAwareMacScheduler* m_scheduler;
};

SliceAwareMacSchedSapProvider::SliceAwareMacSchedSapProvider()
{
}

SliceAwareMacSchedSapProvider::SliceAwareMacSchedSapProvider(SliceAwareMacScheduler* sched)
    : m_scheduler(sched)
{
}

void
SliceAwareMacSchedSapProvider::SchedDlRlcBufferReq(
    const struct MmWaveMacSchedSapProvider::SchedDlRlcBufferReqParameters& params)
{
    m_scheduler->DoSchedDlRlcBufferReq(params);
}

void
SliceAwareMacSchedSapProvider::SchedTriggerReq(
    const struct MmWaveMacSchedSapProvider::SchedTriggerReqParameters& params)
{
    m_scheduler->DoSchedTriggerReq(params);
}

void
SliceAwareMacSchedSapProvider::SchedDlCqiInfoReq(
    const struct MmWaveMacSchedSapProvider::SchedDlCqiInfoReqParameters& params)
{
    m_scheduler->DoSchedDlCqiInfoReq(params);
}

void
SliceAwareMacSchedSapProvider::SchedUlCqiInfoReq(
    const struct MmWaveMacSchedSapProvider::SchedUlCqiInfoReqParameters& params)
{
    m_scheduler->DoSchedUlCqiInfoReq(params);
}

void
SliceAwareMacSchedSapProvider::SchedUlMacCtrlInfoReq(
    const struct MmWaveMacSchedSapProvider::SchedUlMacCtrlInfoReqParameters& params)
{
    m_scheduler->DoSchedUlMacCtrlInfoReq(params);
}

void
SliceAwareMacSchedSapProvider::SchedSetMcs(int mcs)
{
    m_scheduler->DoSchedSetMcs(mcs);
}

const unsigned SliceAwareMacScheduler::m_macHdrSize = 0;
const unsigned SliceAwareMacScheduler::m_subHdrSize = 4;
const unsigned SliceAwareMacScheduler::m_rlcHdrSize = 3;

const double SliceAwareMacScheduler::m_berDl = 0.001;

SliceAwareMacScheduler::SliceAwareMacScheduler()
    : m_nextRnti(0),
      m_nextRntiDl(0),
      m_nextRntiUl(0),
      m_tbUid(0),
      m_macSchedSapUser(0),
      m_macCschedSapUser(0)
{
    NS_LOG_FUNCTION(this);
    m_macSchedSapProvider = new SliceAwareMacSchedSapProvider(this);
    m_macCschedSapProvider = new SliceAwareMacCschedSapProvider(this);
    m_urllcMcsBackoff = 0;
    m_protectDelayCritical = true;
    Instances().push_back(this);
}

SliceAwareMacScheduler::~SliceAwareMacScheduler()
{
    NS_LOG_FUNCTION(this);
    auto& v = Instances();
    v.erase(std::remove(v.begin(), v.end(), this), v.end());
}

std::vector<SliceAwareMacScheduler*>&
SliceAwareMacScheduler::Instances()
{
    static std::vector<SliceAwareMacScheduler*> v;
    return v;
}

int
SliceAwareMacScheduler::SliceOf(uint16_t rnti)
{
    auto it = m_rntiSlice.find(rnti);
    if (it != m_rntiSlice.end())
    {
        return it->second;
    }
    if (!m_rrc || !m_rrc->HasUeManager(rnti))
    {
        return -1;
    }
    uint64_t imsi = m_rrc->GetUeManager(rnti)->GetImsi();
    if (imsi == 0)
    {
        return -1;
    }
    auto& reg = prism::SliceRegistry::Get();
    int s = reg.SliceOfImsi(imsi);
    if (s >= 0)
    {
        m_rntiSlice[rnti] = s;
        // a new RNTI in this cell: the UE is (now) served here, e.g. after a handover
        reg.SetUeCell(imsi, m_cellIdx);
    }
    return s;
}

int
SliceAwareMacScheduler::UrllcBackoff() const
{
    // the orchestrator's run-time choice (v2.2 AI), else the UrllcMcsBackoff attribute
    int o = prism::SliceRegistry::Get().urllcMcsBackoffOverride;
    return o >= 0 ? o : static_cast<int>(m_urllcMcsBackoff);
}

int
SliceAwareMacScheduler::DelayCriticalReserve(int symAvail)
{
    auto& reg = prism::SliceRegistry::Get();
    if (!m_protectDelayCritical || reg.policy == prism::Policy::SHARED || reg.slices.empty())
    {
        return 0;
    }
    int reserve = 0;
    for (auto& rb : m_rlcBufferReq)
    {
        int s = SliceOf(rb.m_rnti);
        if (s < 0 || !reg.slices[s].delayCritical ||
            (reg.policy == prism::Policy::ORCHESTRATED && !reg.active[s]))
        {
            continue;
        }
        unsigned bytes = rb.m_rlcTransmissionQueueSize + rb.m_rlcRetransmissionQueueSize +
                         rb.m_rlcStatusPduSize;
        if (bytes == 0)
        {
            continue;
        }
        auto itCqi = m_wbCqiRxed.find(rb.m_rnti);
        uint8_t cqi = itCqi != m_wbCqiRxed.end() ? itCqi->second : 1;
        if (cqi == 0 && !m_fixedMcsDl)
        {
            continue;
        }
        int mcs = m_fixedMcsDl ? m_mcsDefaultDl : m_amc->GetMcsFromCqi(cqi);
        mcs = std::max(0, mcs - UrllcBackoff());
        unsigned tb = 0;
        reserve += CalcMinTbSizeNumSym(mcs, bytes + m_rlcHdrSize + m_subHdrSize + 10, tb);
        if (reserve >= symAvail)
        {
            break;
        }
    }
    return std::min(reserve, symAvail);
}

void
SliceAwareMacScheduler::PlaceDelayCriticalFirst(
    MmWaveMacSchedSapUser::SchedConfigIndParameters& ret)
{
    auto& reg = prism::SliceRegistry::Get();
    if (!m_dcFirst || !m_protectDelayCritical || reg.policy == prism::Policy::SHARED ||
        reg.slices.empty())
    {
        return;
    }
    auto& ttis = ret.m_slotAllocInfo.m_ttiAllocInfo;
    auto isDlData = [](const TtiAllocInfo& t) {
        return t.m_tddMode == TtiAllocInfo::DL_slotAllocInfo && t.m_ttiType != TtiAllocInfo::CTRL;
    };
    // DL data allocations (retransmissions, then new data) form one contiguous run after the
    // DL control TTI, with increasing symbol starts and TTI indices.
    size_t b = 0;
    while (b < ttis.size() && !isDlData(ttis[b]))
    {
        ++b;
    }
    size_t e = b;
    while (e < ttis.size() && isDlData(ttis[e]))
    {
        ++e;
    }
    if (e - b < 2)
    {
        return;
    }
    uint8_t symStart = ttis[b].m_dci.m_symStart;
    std::vector<uint8_t> ttiIdx;
    for (size_t i = b; i < e; ++i)
    {
        ttiIdx.push_back(ttis[i].m_ttiIdx);
    }
    std::stable_partition(ttis.begin() + b, ttis.begin() + e, [&](const TtiAllocInfo& t) {
        int s = SliceOf(t.m_dci.m_rnti);
        return s >= 0 && reg.slices[s].delayCritical;
    });
    // same symbols in total, so the UL allocations that follow keep their positions
    for (size_t i = b; i < e; ++i)
    {
        ttis[i].m_dci.m_symStart = symStart;
        ttis[i].m_ttiIdx = ttiIdx[i - b];
        symStart += ttis[i].m_dci.m_numSym;
    }
}

bool
SliceAwareMacScheduler::RetxFits(uint16_t rnti, int numSym, int symAvail)
{
    if (symAvail < numSym)
    {
        return false;
    }
    if (m_dcReserve <= 0 || symAvail - numSym >= m_dcReserve)
    {
        return true;
    }
    int s = SliceOf(rnti);
    if (s >= 0 && prism::SliceRegistry::Get().slices[s].delayCritical)
    {
        return true;
    }
    // a TB too large to ever fit next to the reserve is not starved: it may take a free slot
    return numSym > int(m_numDataSymbols) - m_dcReserve && symAvail == int(m_numDataSymbols);
}

template <typename UeMap>
void
SliceAwareMacScheduler::ReportSlot(const UeMap& ueInfo)
{
    auto& reg = prism::SliceRegistry::Get();
    const size_t n = reg.slices.size();
    if (n == 0)
    {
        return;
    }
    std::vector<double> sym(n, 0.0), retx(n, 0.0), unserved(n, 0.0), bps(n, 0.0), backlog(n, 0.0);
    std::vector<uint8_t> has(n, 0);
    std::vector<int> cnt(n, 0);
    for (auto& kv : ueInfo)
    {
        int s = SliceOf(kv.first);
        if (s < 0)
        {
            continue;
        }
        sym[s] += kv.second.m_dlSymbols + kv.second.m_ulSymbols + kv.second.m_dlSymbolsRetx +
                  kv.second.m_ulSymbolsRetx;
        retx[s] += kv.second.m_dlSymbolsRetx + kv.second.m_ulSymbolsRetx;
        if (kv.second.m_maxDlSymbols > 0 && kv.second.m_dlSymbols == 0 && kv.second.m_dlSymbolsRetx == 0)
        {
            unserved[s] += 1;
        }
        if (kv.second.m_maxDlSymbols > 0)
        {
            bps[s] += 8.0 * m_amc->CalculateTbSize(kv.second.m_dlMcs, 1);
            cnt[s]++;
        }
    }
    for (size_t s = 0; s < n; ++s)
    {
        if (cnt[s])
        {
            bps[s] /= cnt[s];
            has[s] = 1;
        }
    }
    for (auto& rb : m_rlcBufferReq)
    {
        int s = SliceOf(rb.m_rnti);
        if (s >= 0)
        {
            backlog[s] += rb.m_rlcTransmissionQueueSize + rb.m_rlcRetransmissionQueueSize;
        }
    }
    reg.OnSlot(m_cellIdx, sym, retx, unserved, bps, has, backlog);
}

/* Slice-aware split of the data symbols left after HARQ retransmissions.
 * STATIC:       each slice spends a credit of staticShare * dataSymPerSlot per slot; no lending.
 * PRIORITY:     strict 5QI priority order.
 * ORCHESTRATED: (B0) delay-critical slices up to their need / max share (attribute
 *               DelayCriticalBeforeGuarantees); (A0) mMTC access floor; (A) guaranteed bit rate
 *               converted to symbols at the slice's current link efficiency, paid from a credit
 *               that carries over between slots, in priority order; (B) any remaining
 *               delay-critical need; (C) other slices up to the orchestrator quota; (D) idle
 *               symbols lent to SHARED slices up to max share. UEs without a known slice get
 *               leftovers. */
template <typename UeMap>
void
SliceAwareMacScheduler::AllocateBySlice(UeMap& ueInfo, int symAvail)
{
    auto& reg = prism::SliceRegistry::Get();
    const size_t n = reg.slices.size();
    const size_t groups = n + 1; // last group = unclassified
    if (m_guarCredit.size() != n)
    {
        m_guarCredit.assign(n, 0.0);
        m_floorCredit.assign(n, 0.0);
        m_quotaCredit.assign(n, 0.0);
        m_staticCredit.assign(n, 0.0);
        m_sliceRr.assign(groups, 0);
    }

    std::vector<std::vector<uint16_t>> members(groups);
    std::vector<int> need(groups, 0);
    std::vector<double> bpsSum(n, 0.0);
    std::vector<int> bpsCnt(n, 0);
    for (auto& kv : ueInfo)
    {
        int s = SliceOf(kv.first);
        size_t g = s < 0 ? n : static_cast<size_t>(s);
        int d = (kv.second.m_maxDlSymbols - kv.second.m_dlSymbols) +
                (kv.second.m_maxUlSymbols - kv.second.m_ulSymbols);
        if (d <= 0)
        {
            continue;
        }
        members[g].push_back(kv.first);
        need[g] += d;
        if (s >= 0 && kv.second.m_maxDlSymbols > 0)
        {
            bpsSum[s] += 8.0 * m_amc->CalculateTbSize(kv.second.m_dlMcs, 1);
            bpsCnt[s]++;
        }
    }

    std::vector<int> alloc(groups, 0);
    int left = symAvail;
    std::vector<size_t> prio(n);
    for (size_t i = 0; i < n; ++i)
    {
        prio[i] = i;
    }
    std::stable_sort(prio.begin(), prio.end(), [&](size_t a, size_t b) {
        return reg.slices[a].priorityLevel < reg.slices[b].priorityLevel;
    });
    const double perSlot = reg.dataSymPerSlot;
    auto give = [&](size_t g, int amount) {
        amount = std::max(0, std::min({amount, need[g] - alloc[g], left}));
        alloc[g] += amount;
        left -= amount;
        return amount;
    };
    auto capSym = [&](size_t s) {
        return std::max(1, static_cast<int>(std::floor(reg.slices[s].maxShare * perSlot + 1e-9)));
    };

    switch (reg.policy)
    {
    case prism::Policy::STATIC:
        for (size_t s : prio)
        {
            double rate = reg.slices[s].staticShare * perSlot;
            m_staticCredit[s] = std::min(m_staticCredit[s] + rate, 4.0 * rate + 1.0);
            int a = give(s, static_cast<int>(std::floor(m_staticCredit[s] + 1e-9)));
            m_staticCredit[s] -= a;
        }
        break;
    case prism::Policy::PRIORITY:
        for (size_t s : prio)
        {
            give(s, need[s]);
        }
        break;
    case prism::Policy::ORCHESTRATED: {
        double slotS = reg.slotS;
        for (size_t s : prio)
        {
            if (!reg.active[s])
            {
                m_guarCredit[s] = 0;
                m_quotaCredit[s] = 0;
                continue;
            }
            double bps = bpsCnt[s] ? bpsSum[s] / bpsCnt[s] : reg.LastBitsPerSym(s);
            // this cell's part of the network-wide guarantee: the share of the slice's UEs it
            // serves (exactly 1 with a single cell, so the v1 arithmetic is unchanged)
            double share = reg.SliceUeShare(m_cellIdx, static_cast<int>(s));
            double gRate = bps > 0 ? reg.slices[s].gbrMbps * share * 1e6 * slotS / bps
                                   : reg.slices[s].maxShare * perSlot;
            m_guarCredit[s] = std::min(m_guarCredit[s] + gRate, 4.0 * gRate + 1.0);
            double qRate = reg.QuotaSym(m_cellIdx, static_cast<int>(s));
            m_quotaCredit[s] = std::min(m_quotaCredit[s] + qRate, 4.0 * qRate + 1.0);
        }
        // (B0) delay-critical slices first. Their budget (1 ms) is shorter than the time any other
        // slice can wait for its guarantee: guarantee credit carries over to later slots, so a
        // guarantee is still honoured over the control period, but banked credit (up to 4 slots'
        // worth) must not be paid out ahead of a packet that would otherwise miss its deadline.
        // Only while the slice's offered traffic conforms to its contract: a slice breaching its
        // contract must not pre-empt other tenants (isolation); its excess waits for (A)/(B).
        if (m_dcBeforeGuarantees)
        {
            for (size_t s : prio)
            {
                if (reg.active[s] && reg.slices[s].delayCritical && reg.WithinContract(static_cast<int>(s)))
                {
                    int a = give(s, capSym(s) - alloc[s]);
                    m_guarCredit[s] = std::max(m_guarCredit[s] - a, 0.0);
                    m_quotaCredit[s] = std::max(m_quotaCredit[s] - a, -4.0 * perSlot);
                }
            }
        }
        // (A0) access floor for connection-priority (mMTC) slices, rule R2a
        for (size_t s : prio)
        {
            if (!reg.active[s] || reg.slices[s].minShare <= 0)
            {
                m_floorCredit[s] = 0;
                continue;
            }
            double fRate = reg.slices[s].minShare * perSlot;
            m_floorCredit[s] = std::min(m_floorCredit[s] + fRate, 4.0 * fRate + 1.0);
            int a = give(s, static_cast<int>(std::floor(m_floorCredit[s] + 1e-9)));
            m_floorCredit[s] -= a;
            m_guarCredit[s] = std::max(m_guarCredit[s] - a, 0.0);
            m_quotaCredit[s] = std::max(m_quotaCredit[s] - a, -4.0 * perSlot);
        }
        // (A) guarantees
        for (size_t s : prio)
        {
            if (!reg.active[s])
            {
                continue;
            }
            int a = give(s, static_cast<int>(std::floor(m_guarCredit[s] + 1e-9)));
            m_guarCredit[s] -= a;
            m_quotaCredit[s] = std::max(m_quotaCredit[s] - a, -4.0 * perSlot);
        }
        // (B) delay-critical
        for (size_t s : prio)
        {
            if (reg.active[s] && reg.slices[s].delayCritical)
            {
                int a = give(s, capSym(s) - alloc[s]);
                m_quotaCredit[s] = std::max(m_quotaCredit[s] - a, -4.0 * perSlot);
            }
        }
        // (C) quotas
        for (size_t s : prio)
        {
            if (reg.active[s] && !reg.slices[s].delayCritical)
            {
                int room = std::min(static_cast<int>(std::floor(m_quotaCredit[s] + 1e-9)),
                                    capSym(s) - alloc[s]);
                int a = give(s, room);
                m_quotaCredit[s] -= a;
            }
        }
        // (D) lending idle symbols
        for (size_t s : prio)
        {
            if (reg.active[s] && reg.slices[s].shared)
            {
                give(s, capSym(s) - alloc[s]);
            }
        }
        break;
    }
    default:
        break;
    }
    give(n, left); // unclassified UEs (e.g. before RRC setup completes)

    // spread each group's symbols over its UEs, one symbol at a time, rotating the start UE.
    // Non-delay-critical UEs get at most (slot - peak URLLC reserve) symbols, so a HARQ
    // retransmission of their block can later be sent next to queued URLLC data.
    int ueCapOther = static_cast<int>(perSlot);
    if (m_protectDelayCritical)
    {
        ueCapOther = std::max(1, static_cast<int>(perSlot) - m_lastDcReserve);
    }
    for (size_t g = 0; g < groups; ++g)
    {
        auto& m = members[g];
        if (m.empty() || alloc[g] == 0)
        {
            continue;
        }
        bool dc = g < n && reg.slices[g].delayCritical;
        int ueCap = dc ? static_cast<int>(perSlot) : ueCapOther;
        size_t start = m_sliceRr[g] % m.size();
        int rem = alloc[g];
        // Uplink first symbol. The loop below serves a UE's downlink before its uplink, so a UE
        // whose downlink backlog exceeds a slot's worth never gets an uplink grant. Its RLC STATUS
        // PDUs (acknowledged mode) then never reach the gNB, the RLC transmit window stalls, the
        // downlink buffer fills and keeps the uplink starved: a permanent deadlock observed at the
        // eMBB flash-crowd peak. Give every UE with pending uplink one uplink symbol first.
        // Delay-critical slices are excluded by default (UplinkFirstDelayCritical=false): their
        // small packets never build a backlog that could starve their own uplink, and the extra
        // uplink symbol would otherwise be taken out of the slot a URLLC packet needs.
        if (m_ulFirstSymbol && (!dc || m_ulFirstDelayCritical))
        {
            for (size_t k = 0; k < m.size() && rem > 0; ++k)
            {
                uint16_t rnti = m[(start + k) % m.size()];
                auto& ue = ueInfo[rnti];
                // UplinkFirstOnlyBacklogged: only UEs whose downlink backlog exceeds what they can
                // receive in one slot - the only state in which the loop below can starve them.
                // UplinkFirstMinGapSlots: only once the UE has gone that many slots without a new
                // uplink grant (anti-starvation timer); at normal load uplink is served in the
                // natural gaps and this never fires.
                auto itLast = m_lastUlSlot.find(rnti);
                bool starved = m_ulFirstMinGap == 0 || itLast == m_lastUlSlot.end() ||
                               m_slotCount - itLast->second >= m_ulFirstMinGap;
                if (ue.m_ulSymbols == 0 && ue.m_ulSymbols < ue.m_maxUlSymbols &&
                    ue.m_dlSymbols + ue.m_ulSymbols < ueCap &&
                    (!m_ulFirstOnlyBacklogged || int(ue.m_maxDlSymbols) >= ueCap) && starved)
                {
                    ue.m_ulSymbols++;
                    rem--;
                }
            }
        }
        bool progress = true;
        while (rem > 0 && progress)
        {
            progress = false;
            for (size_t k = 0; k < m.size() && rem > 0; ++k)
            {
                auto& ue = ueInfo[m[(start + k) % m.size()]];
                if (ue.m_dlSymbols + ue.m_ulSymbols >= ueCap)
                {
                    continue;
                }
                if (ue.m_dlSymbols < ue.m_maxDlSymbols)
                {
                    ue.m_dlSymbols++;
                    rem--;
                    progress = true;
                }
                else if (ue.m_ulSymbols < ue.m_maxUlSymbols)
                {
                    ue.m_ulSymbols++;
                    rem--;
                    progress = true;
                }
            }
        }
        for (uint16_t rnti : m)
        {
            if (ueInfo[rnti].m_ulSymbols > 0)
            {
                m_lastUlSlot[rnti] = m_slotCount; // new uplink grant in this slot
            }
        }
        m_sliceRr[g] = start + 1;
    }
}

void
SliceAwareMacScheduler::DoDispose(void)
{
    NS_LOG_FUNCTION(this);
    m_wbCqiRxed.clear();
    m_dlHarqProcessesDciInfoMap.clear();
    m_dlHarqProcessesTimer.clear();
    m_dlHarqProcessesRlcPduMap.clear();
    m_dlHarqInfoList.clear();
    m_ulHarqCurrentProcessId.clear();
    m_ulHarqProcessesStatus.clear();
    m_ulHarqProcessesTimer.clear();
    m_ulHarqProcessesDciInfoMap.clear();
    delete m_macCschedSapProvider;
    delete m_macSchedSapProvider;
}

TypeId
SliceAwareMacScheduler::GetTypeId(void)
{
    static TypeId tid =
        TypeId("ns3::SliceAwareMacScheduler")
            .SetParent<MmWaveMacScheduler>()
            .AddConstructor<SliceAwareMacScheduler>()
            .AddAttribute("CqiTimerThreshold",
                          "The number of TTIs a CQI is valid (default 1000 - 1 sec.)",
                          UintegerValue(100),
                          MakeUintegerAccessor(&SliceAwareMacScheduler::m_cqiTimersThreshold),
                          MakeUintegerChecker<uint32_t>())
            .AddAttribute("HarqEnabled",
                          "Activate/Deactivate the HARQ [by default is active].",
                          BooleanValue(true),
                          MakeBooleanAccessor(&SliceAwareMacScheduler::m_harqOn),
                          MakeBooleanChecker())
            .AddAttribute("FixedMcsDl",
                          "Fix MCS to value set in McsDlDefault (for testing)",
                          BooleanValue(false),
                          MakeBooleanAccessor(&SliceAwareMacScheduler::m_fixedMcsDl),
                          MakeBooleanChecker())
            .AddAttribute("McsDefaultDl",
                          "Fixed DL MCS (for testing)",
                          UintegerValue(1),
                          MakeUintegerAccessor(&SliceAwareMacScheduler::m_mcsDefaultDl),
                          MakeUintegerChecker<uint8_t>())
            .AddAttribute("FixedMcsUl",
                          "Fix MCS to value set in McsUlDefault (for testing)",
                          BooleanValue(false),
                          MakeBooleanAccessor(&SliceAwareMacScheduler::m_fixedMcsUl),
                          MakeBooleanChecker())
            .AddAttribute("McsDefaultUl",
                          "Fixed UL MCS (for testing)",
                          UintegerValue(1),
                          MakeUintegerAccessor(&SliceAwareMacScheduler::m_mcsDefaultUl),
                          MakeUintegerChecker<uint8_t>())
            .AddAttribute("DlSchedOnly",
                          "Only schedule downlink traffic (for testing)",
                          BooleanValue(false),
                          MakeBooleanAccessor(&SliceAwareMacScheduler::m_dlOnly),
                          MakeBooleanChecker())
            .AddAttribute("UlSchedOnly",
                          "Only schedule uplink traffic (for testing)",
                          BooleanValue(false),
                          MakeBooleanAccessor(&SliceAwareMacScheduler::m_ulOnly),
                          MakeBooleanChecker())
            .AddAttribute("FixedTti",
                          "Fix slot size",
                          BooleanValue(false),
                          MakeBooleanAccessor(&SliceAwareMacScheduler::m_fixedTti),
                          MakeBooleanChecker())
            .AddAttribute("SymPerSlot",
                          "Number of symbols per slot in Fixed TTI mode",
                          UintegerValue(6),
                          MakeUintegerAccessor(&SliceAwareMacScheduler::m_symPerSlot),
                          MakeUintegerChecker<uint8_t>())
            .AddAttribute("ProtectDelayCritical",
                          "With slicing enabled: HARQ retransmissions of non-delay-critical slices "
                          "leave room for queued delay-critical data, and their new transport "
                          "blocks are sized so that later retransmissions fit next to it",
                          BooleanValue(true),
                          MakeBooleanAccessor(&SliceAwareMacScheduler::m_protectDelayCritical),
                          MakeBooleanChecker())
            .AddAttribute("DelayCriticalFirst",
                          "With slicing enabled: delay-critical DL transmissions (new data and "
                          "HARQ retransmissions) take the earliest data symbols of the slot",
                          BooleanValue(true),
                          MakeBooleanAccessor(&SliceAwareMacScheduler::m_dcFirst),
                          MakeBooleanChecker())
            .AddAttribute("UplinkFirstSymbol",
                          "With slicing enabled: every UE with pending uplink (RLC status, BSR) "
                          "gets one uplink symbol before more downlink, so acknowledged-mode "
                          "status reports cannot be starved by the UE's own downlink backlog",
                          BooleanValue(true),
                          MakeBooleanAccessor(&SliceAwareMacScheduler::m_ulFirstSymbol),
                          MakeBooleanChecker())
            .AddAttribute("UplinkFirstMinGapSlots",
                          "Apply UplinkFirstSymbol only to UEs without a new uplink grant for at "
                          "least this many slots (anti-starvation timer); 0 disables the timer",
                          UintegerValue(0),
                          MakeUintegerAccessor(&SliceAwareMacScheduler::m_ulFirstMinGap),
                          MakeUintegerChecker<uint32_t>())
            .AddAttribute("UplinkFirstOnlyBacklogged",
                          "Apply UplinkFirstSymbol only to UEs whose downlink backlog exceeds one "
                          "slot's worth of symbols (the only state in which uplink can be starved)",
                          BooleanValue(true),
                          MakeBooleanAccessor(&SliceAwareMacScheduler::m_ulFirstOnlyBacklogged),
                          MakeBooleanChecker())
            .AddAttribute("UplinkFirstDelayCritical",
                          "Also apply UplinkFirstSymbol to delay-critical slices",
                          BooleanValue(false),
                          MakeBooleanAccessor(&SliceAwareMacScheduler::m_ulFirstDelayCritical),
                          MakeBooleanChecker())
            .AddAttribute("DelayCriticalBeforeGuarantees",
                          "Orchestrated policy: serve delay-critical slices before paying out other "
                          "slices' guarantee credit within a slot (credit carries over, so "
                          "guarantees still hold over the control period)",
                          BooleanValue(true),
                          MakeBooleanAccessor(&SliceAwareMacScheduler::m_dcBeforeGuarantees),
                          MakeBooleanChecker())
            .AddAttribute("UrllcMcsBackoff",
                          "MCS indices subtracted for URLLC-slice UEs (low-BLER link adaptation, "
                          "cf. TS 38.214 MCS table 3)",
                          UintegerValue(0),
                          MakeUintegerAccessor(&SliceAwareMacScheduler::m_urllcMcsBackoff),
                          MakeUintegerChecker<uint8_t>());

    return tid;
}

void
SliceAwareMacScheduler::SetMacSchedSapUser(MmWaveMacSchedSapUser* sap)
{
    m_macSchedSapUser = sap;
}

void
SliceAwareMacScheduler::SetMacCschedSapUser(MmWaveMacCschedSapUser* sap)
{
    m_macCschedSapUser = sap;
}

MmWaveMacSchedSapProvider*
SliceAwareMacScheduler::GetMacSchedSapProvider()
{
    return m_macSchedSapProvider;
}

MmWaveMacCschedSapProvider*
SliceAwareMacScheduler::GetMacCschedSapProvider()
{
    return m_macCschedSapProvider;
}

void
SliceAwareMacScheduler::ConfigureCommonParameters(Ptr<MmWavePhyMacCommon> config)
{
    m_phyMacConfig = config;
    m_amc = CreateObject<MmWaveAmc>(m_phyMacConfig);
    m_numHarqProcess = m_phyMacConfig->GetNumHarqProcess();
    m_harqTimeout = m_phyMacConfig->GetHarqTimeout();
    m_numDataSymbols = m_phyMacConfig->GetSymbPerSlot() - m_phyMacConfig->GetDlCtrlSymbols() -
                       m_phyMacConfig->GetUlCtrlSymbols();
}

void
SliceAwareMacScheduler::DoSchedDlRlcBufferReq(
    const struct MmWaveMacSchedSapProvider::SchedDlRlcBufferReqParameters& params)
{
    NS_LOG_FUNCTION(this << params.m_rnti << (uint32_t)params.m_logicalChannelIdentity);
    // API generated by RLC for updating RLC parameters on a LC (tx and retx queues)
    std::list<MmWaveMacSchedSapProvider::SchedDlRlcBufferReqParameters>::iterator it =
        m_rlcBufferReq.begin();
    bool newLc = true;
    while (it != m_rlcBufferReq.end())
    {
        // remove old entries of this UE-LC
        if (((*it).m_rnti == params.m_rnti) &&
            ((*it).m_logicalChannelIdentity == params.m_logicalChannelIdentity))
        {
            it = m_rlcBufferReq.erase(it);
            newLc = false;
        }
        else
        {
            ++it;
        }
    }
    // add the new parameters
    m_rlcBufferReq.insert(it, params);
    NS_LOG_INFO("BSR for RNTI " << params.m_rnti << " LC "
                                << (uint16_t)params.m_logicalChannelIdentity << " RLC tx size "
                                << params.m_rlcTransmissionQueueSize << " RLC retx size "
                                << params.m_rlcRetransmissionQueueSize << " RLC stat size "
                                << params.m_rlcStatusPduSize);
    // initialize statistics of the flow in case of new flows
    if (newLc == true)
    {
        m_wbCqiRxed.insert(
            std::pair<uint16_t, uint8_t>(params.m_rnti, 1)); // only codeword 0 at this stage (SISO)
        // initialized to 1 (i.e., the lowest value for transmitting a signal)
        m_wbCqiTimers.insert(std::pair<uint16_t, uint32_t>(params.m_rnti, m_cqiTimersThreshold));
    }
}

void
SliceAwareMacScheduler::DoSchedDlCqiInfoReq(
    const struct MmWaveMacSchedSapProvider::SchedDlCqiInfoReqParameters& params)
{
    NS_LOG_FUNCTION(this);

    std::map<uint16_t, uint8_t>::iterator it;
    for (unsigned int i = 0; i < params.m_cqiList.size(); i++)
    {
        if (params.m_cqiList.at(i).m_cqiType == DlCqiInfo::WB)
        {
            // wideband CQI reporting
            std::map<uint16_t, uint8_t>::iterator it;
            uint16_t rnti = params.m_cqiList.at(i).m_rnti;
            it = m_wbCqiRxed.find(rnti);
            if (it == m_wbCqiRxed.end())
            {
                // create the new entry
                m_wbCqiRxed.insert(std::pair<uint16_t, uint8_t>(
                    rnti,
                    params.m_cqiList.at(i).m_wbCqi)); // only codeword 0 at this stage (SISO)
                // generate correspondent timer
                m_wbCqiTimers.insert(std::pair<uint16_t, uint32_t>(rnti, m_cqiTimersThreshold));
            }
            else
            {
                // update the CQI value
                (*it).second = params.m_cqiList.at(i).m_wbCqi;
                // update correspondent timer
                std::map<uint16_t, uint32_t>::iterator itTimers;
                itTimers = m_wbCqiTimers.find(rnti);
                (*itTimers).second = m_cqiTimersThreshold;
            }
        }
        else if (params.m_cqiList.at(i).m_cqiType == DlCqiInfo::SB)
        {
            // subband CQI reporting high layer configured
            // Not used by RR Scheduler
        }
        else
        {
            NS_LOG_ERROR(this << " CQI type unknown");
        }
    }
}

void
SliceAwareMacScheduler::DoSchedUlCqiInfoReq(
    const struct MmWaveMacSchedSapProvider::SchedUlCqiInfoReqParameters& params)
{
    NS_LOG_FUNCTION(this);

    uint32_t frameNum = params.m_sfnSf.m_frameNum;
    uint8_t subframeNum = params.m_sfnSf.m_sfNum;
    uint8_t slotNum = params.m_sfnSf.m_slotNum;
    uint8_t symNum = params.m_sfnSf.m_symStart;

    switch (params.m_ulCqi.m_type)
    {
    case UlCqiInfo::PUSCH: {
        std::map<uint32_t, struct AllocMapElem>::iterator itMap;
        std::map<uint16_t, struct UlCqiMapElem>::iterator itCqi;
        itMap = m_ulAllocationMap.find(params.m_sfnSf.Encode());
        if (itMap == m_ulAllocationMap.end())
        {
            NS_LOG_INFO(this << " Does not find info on allocation, size : "
                             << m_ulAllocationMap.size());
            return;
        }
        NS_ASSERT_MSG(itMap->second.m_rntiPerChunk.size() == m_phyMacConfig->GetNumRb(),
                      "SINR chunk map must cover full BW in TDMA mode");
        for (unsigned i = 0; i < itMap->second.m_rntiPerChunk.size(); i++)
        {
            // convert from fixed point notation Sxxxxxxxxxxx.xxx to double
            // double sinr = LteFfConverter::fpS11dot3toDouble (params.m_ulCqi.m_sinr.at (i));
            itCqi = m_ueUlCqi.find(itMap->second.m_rntiPerChunk.at(i));
            if (itCqi == m_ueUlCqi.end())
            {
                // create a new entry
                std::vector<double> newCqi;
                for (uint32_t j = 0; j < m_phyMacConfig->GetNumRb(); j++)
                {
                    unsigned chunkInd = i;
                    if (chunkInd == j)
                    {
                        newCqi.push_back(params.m_ulCqi.m_sinr.at(i));
                        NS_LOG_INFO("UL CQI report for RNTI "
                                    << itMap->second.m_rntiPerChunk.at(i) << " chunk " << i
                                    << " SINR " << params.m_ulCqi.m_sinr.at(i) << " frame "
                                    << frameNum << " subframe " << +subframeNum << " slot "
                                    << +slotNum << " startSym " << +symNum);
                    }
                    else
                    {
                        // initialize with NO_SINR value.
                        newCqi.push_back(30.0);
                    }
                }
                m_ueUlCqi.insert(std::pair<uint16_t, struct UlCqiMapElem>(
                    itMap->second.m_rntiPerChunk.at(i),
                    UlCqiMapElem(newCqi, itMap->second.m_numSym, itMap->second.m_tbSize)));
                // generate correspondent timer
                m_ueCqiTimers.insert(
                    std::pair<uint16_t, uint32_t>(itMap->second.m_rntiPerChunk.at(i),
                                                  m_cqiTimersThreshold));
            }
            else
            {
                // update the value
                (*itCqi).second.m_ueUlCqi.at(i) = params.m_ulCqi.m_sinr.at(i);
                (*itCqi).second.m_numSym = itMap->second.m_numSym;
                (*itCqi).second.m_tbSize = itMap->second.m_tbSize;
                // update correspondent timer
                std::map<uint16_t, uint32_t>::iterator itTimers;
                itTimers = m_ueCqiTimers.find(itMap->second.m_rntiPerChunk.at(i));
                (*itTimers).second = m_cqiTimersThreshold;

                NS_LOG_INFO("UL CQI report for RNTI "
                            << itMap->second.m_rntiPerChunk.at(i) << " chunk " << i << " SINR "
                            << params.m_ulCqi.m_sinr.at(i) << " frame " << frameNum << " subframe "
                            << +subframeNum << " slot " << +slotNum << " startSym " << +symNum);
            }
        }
        // remove obsolete info on allocation
        m_ulAllocationMap.erase(itMap);
    }
    break;
    default:
        NS_FATAL_ERROR("Unknown type of UL-CQI");
    }
    return;
}

void
SliceAwareMacScheduler::RefreshHarqProcesses()
{
    NS_LOG_FUNCTION(this);

    std::map<uint16_t, DlHarqProcessesTimer_t>::iterator itTimers;
    for (itTimers = m_dlHarqProcessesTimer.begin(); itTimers != m_dlHarqProcessesTimer.end();
         itTimers++)
    {
        for (uint16_t i = 0; i < m_phyMacConfig->GetNumHarqProcess(); i++)
        {
            if ((*itTimers).second.at(i) == m_phyMacConfig->GetHarqTimeout())
            { // reset HARQ process
                NS_LOG_INFO(this << " Reset HARQ proc " << i << " for RNTI " << (*itTimers).first);
                std::map<uint16_t, DlHarqProcessesStatus_t>::iterator itStat =
                    m_dlHarqProcessesStatus.find((*itTimers).first);
                if (itStat == m_dlHarqProcessesStatus.end())
                {
                    NS_FATAL_ERROR("No Process Id Status found for this RNTI "
                                   << (*itTimers).first);
                }
                (*itStat).second.at(i) = 0;
                (*itTimers).second.at(i) = 0;
            }
            else
            {
                (*itTimers).second.at(i)++;
            }
        }
    }

    std::map<uint16_t, UlHarqProcessesTimer_t>::iterator itTimers2;
    for (itTimers2 = m_ulHarqProcessesTimer.begin(); itTimers2 != m_ulHarqProcessesTimer.end();
         itTimers2++)
    {
        for (uint16_t i = 0; i < m_phyMacConfig->GetNumHarqProcess(); i++)
        {
            if ((*itTimers2).second.at(i) == m_phyMacConfig->GetHarqTimeout())
            { // reset HARQ process
                NS_LOG_INFO(this << " Reset HARQ proc " << i << " for RNTI " << (*itTimers2).first);
                std::map<uint16_t, UlHarqProcessesStatus_t>::iterator itStat =
                    m_ulHarqProcessesStatus.find((*itTimers2).first);
                if (itStat == m_ulHarqProcessesStatus.end())
                {
                    NS_FATAL_ERROR("No Process Id Status found for this RNTI "
                                   << (*itTimers2).first);
                }
                (*itStat).second.at(i) = 0;
                (*itTimers2).second.at(i) = 0;
            }
            else
            {
                (*itTimers2).second.at(i)++;
            }
        }
    }
}

uint8_t
SliceAwareMacScheduler::UpdateDlHarqProcessId(uint16_t rnti)
{
    NS_LOG_FUNCTION(this << rnti);

    if (m_harqOn == false)
    {
        uint8_t tbUid = m_tbUid;
        m_tbUid = (m_tbUid + 1) % m_phyMacConfig->GetNumHarqProcess();
        return tbUid;
    }

    //  std::map <uint16_t, uint8_t>::iterator it = m_dlHarqCurrentProcessId.find (rnti);
    //  if (it == m_dlHarqCurrentProcessId.end ())
    //  {
    //      NS_FATAL_ERROR ("No Process Id found for this RNTI " << rnti);
    //  }
    std::map<uint16_t, DlHarqProcessesStatus_t>::iterator itStat =
        m_dlHarqProcessesStatus.find(rnti);
    if (itStat == m_dlHarqProcessesStatus.end())
    {
        NS_FATAL_ERROR("No Process Id Statusfound for this RNTI " << rnti);
    }

    // search for available process ID, if none available return numHarqProcess
    uint8_t harqId = m_phyMacConfig->GetNumHarqProcess();
    for (unsigned i = 0; i < m_phyMacConfig->GetNumHarqProcess(); i++)
    {
        if (itStat->second[i] == 0)
        {
            itStat->second[i] = 1;
            harqId = i;
            break;
        }
    }
    return harqId;

    //  uint8_t i = (*it).second;
    //  do
    //  {
    //      i = (i + 1) % m_phyMacConfig->GetNumHarqProcess ();
    //  }
    //  while ( ((*itStat).second.at (i) != 0)&&(i != (*it).second));
    //  if ((*itStat).second.at (i) == 0)
    //  {
    //      (*it).second = i;
    //      (*itStat).second.at (i) = 1;
    //  }
    //  else
    //  {
    //      return (m_phyMacConfig->GetNumHarqProcess () + 1); // return a not valid harq proc id
    //  }
    //
    //  return ((*it).second);
}

uint8_t
SliceAwareMacScheduler::UpdateUlHarqProcessId(uint16_t rnti)
{
    NS_LOG_FUNCTION(this << rnti);

    if (m_harqOn == false)
    {
        uint8_t tbUid = m_tbUid;
        m_tbUid = (m_tbUid + 1) % m_phyMacConfig->GetNumHarqProcess();
        return tbUid;
    }

    //  std::map <uint16_t, uint8_t>::iterator it = m_ulHarqCurrentProcessId.find (rnti);
    //  if (it == m_ulHarqCurrentProcessId.end ())
    //  {
    //      NS_FATAL_ERROR ("No Process Id found for this RNTI " << rnti);
    //  }
    std::map<uint16_t, UlHarqProcessesStatus_t>::iterator itStat =
        m_ulHarqProcessesStatus.find(rnti);
    if (itStat == m_ulHarqProcessesStatus.end())
    {
        NS_FATAL_ERROR("No Process Id Statusfound for this RNTI " << rnti);
    }

    // search for available process ID, if none available return numHarqProcess+1
    uint8_t harqId = m_phyMacConfig->GetNumHarqProcess();
    for (unsigned i = 0; i < m_phyMacConfig->GetNumHarqProcess(); i++)
    {
        if (itStat->second[i] == 0)
        {
            itStat->second[i] = 1;
            harqId = i;
            break;
        }
    }
    return harqId;
}

unsigned
SliceAwareMacScheduler::CalcMinTbSizeNumSym(unsigned mcs, unsigned bufSize, unsigned& tbSize)
{
    // Bisection line search is used to find the minimum number of slots (OFDM symbols)
    // needed to encode entire buffer.
    MmWaveMacPduHeader dummyMacHeader;
    // unsigned macHdrSize = 10; //dummyMacHeader.GetSerializedSize ();
    int numSymLow = 0;
    int numSymHigh = m_phyMacConfig->GetSymbPerSlot();

    int diff = 0;
    tbSize = m_amc->CalculateTbSize(mcs, numSymHigh); // start with max value, in number of bytes
    while ((unsigned)tbSize > bufSize)
    {
        diff = abs(numSymHigh - numSymLow) / 2;
        if (diff == 0)
        {
            tbSize = m_amc->CalculateTbSize(mcs, numSymHigh);
            return numSymHigh;
        }
        tbSize = m_amc->CalculateTbSize(mcs, numSymHigh - diff);
        if ((unsigned)tbSize >= bufSize)
        {
            numSymHigh -= diff;
        }
        if ((unsigned)tbSize == bufSize)
        {
            return numSymHigh;
        }
        while ((unsigned)tbSize < bufSize)
        {
            diff = abs(numSymHigh - numSymLow) / 2;
            if (diff == 0)
            {
                tbSize = m_amc->CalculateTbSize(mcs, numSymHigh);
                return numSymHigh;
            }
            tbSize = m_amc->CalculateTbSize(mcs, numSymLow + diff);
            if ((unsigned)tbSize <= bufSize)
            {
                numSymLow += diff;
            }
            if ((unsigned)tbSize == bufSize)
            {
                return numSymLow;
            }
        }
    }
    tbSize = m_amc->CalculateTbSize(mcs, numSymHigh);
    return (unsigned)numSymHigh;
}

void
SliceAwareMacScheduler::DoSchedTriggerReq(
    const struct MmWaveMacSchedSapProvider::SchedTriggerReqParameters& params)
{
    NS_LOG_FUNCTION(this);

    uint32_t frameNum = params.m_snfSf.m_frameNum;
    uint8_t sfNum = params.m_snfSf.m_sfNum;
    uint8_t slotNum = params.m_snfSf.m_slotNum;

    MmWaveMacSchedSapUser::SchedConfigIndParameters ret;
    ret.m_sfnSf = params.m_snfSf;
    ret.m_slotAllocInfo.m_sfnSf = ret.m_sfnSf;

    NS_LOG_DEBUG("Creating scheduling allocation info for: frame "
                 << frameNum << " subframe " << +sfNum << " slot " << +slotNum);

    // Add TTI for DL control at the beginning of the slot
    TtiAllocInfo dlCtrlSlot(0, TtiAllocInfo::DL_slotAllocInfo, TtiAllocInfo::CTRL, 0);
    dlCtrlSlot.m_dci.m_numSym = 1;
    dlCtrlSlot.m_dci.m_symStart = 0;
    ret.m_slotAllocInfo.m_ttiAllocInfo.push_back(dlCtrlSlot);
    int resvCtrl = m_phyMacConfig->GetDlCtrlSymbols() + m_phyMacConfig->GetUlCtrlSymbols();
    int symAvail = m_phyMacConfig->GetSymbPerSlot() - resvCtrl;
    uint8_t ttiIdx = 1;
    uint8_t symIdx =
        m_phyMacConfig->GetDlCtrlSymbols(); // symbols reserved for control at beginning of subframe

    // process received CQIs
    RefreshDlCqiMaps();
    RefreshUlCqiMaps();

    // Process DL HARQ feedback
    RefreshHarqProcesses();

    // symbols to keep free for queued delay-critical (URLLC) data before admitting other retx
    m_dcReserve = DelayCriticalReserve(symAvail);
    ++m_slotCount;
    if (++m_reserveSlots >= 400)
    {
        m_reserveSlots = 0;
        m_lastDcReserve = m_dcReserve;
    }
    m_lastDcReserve = std::max(m_lastDcReserve, m_dcReserve);

    // m_rlcBufferReq.sort (SortRlcBufferReq);     // sort list by RNTI
    //  number of DL/UL flows for new transmissions (not HARQ RETX)
    int nFlowsDl = 0;
    int nFlowsUl = 0;
    std::map<uint16_t, struct UeSchedInfo> ueInfo;
    std::map<uint16_t, struct UeSchedInfo>::iterator itUeInfo;
    std::list<MmWaveMacSchedSapProvider::SchedDlRlcBufferReqParameters>::iterator itRlcBuf;

    // retrieve past HARQ retx buffered
    if (m_dlHarqInfoList.size() > 0 && params.m_dlHarqInfoList.size() > 0)
    {
        m_dlHarqInfoList.insert(m_dlHarqInfoList.end(),
                                params.m_dlHarqInfoList.begin(),
                                params.m_dlHarqInfoList.end());
    }
    else if (params.m_dlHarqInfoList.size() > 0)
    {
        m_dlHarqInfoList = params.m_dlHarqInfoList;
    }
    if (m_ulHarqInfoList.size() > 0 && params.m_ulHarqInfoList.size() > 0)
    {
        m_ulHarqInfoList.insert(m_ulHarqInfoList.end(),
                                params.m_ulHarqInfoList.begin(),
                                params.m_ulHarqInfoList.end());
    }
    else if (params.m_ulHarqInfoList.size() > 0)
    {
        m_ulHarqInfoList = params.m_ulHarqInfoList;
    }

    if (m_harqOn == false) // Ignore HARQ feedback
    {
        m_dlHarqInfoList.clear();
    }
    else
    {
        // Process DL HARQ feedback and assign slots for RETX if resources available
        std::vector<struct DlHarqInfo>
            dlInfoListUntxed; // TBs not able to be retransmitted in this sf
        std::vector<struct UlHarqInfo> ulInfoListUntxed;

        for (unsigned i = 0; i < m_dlHarqInfoList.size(); i++)
        {
            if (symAvail == 0)
            {
                break; // no symbols left to allocate
            }
            uint8_t harqId = m_dlHarqInfoList.at(i).m_harqProcessId;
            uint16_t rnti = m_dlHarqInfoList.at(i).m_rnti;
            itUeInfo = ueInfo.find(rnti);
            std::map<uint16_t, UlHarqProcessesStatus_t>::iterator itStat =
                m_dlHarqProcessesStatus.find(rnti);
            std::map<uint16_t, DlHarqRlcPduList_t>::iterator itRlcPdu =
                m_dlHarqProcessesRlcPduMap.find(rnti);
            if (itStat == m_dlHarqProcessesStatus.end() || itRlcPdu == m_dlHarqProcessesRlcPduMap.end())
            {
                // PRISM v2: feedback of a UE this cell has released (it handed over while the
                // feedback was in flight). ns-3's stock scheduler aborts the simulation here; the
                // UE's HARQ state now lives in its new cell, so the stale feedback is dropped.
                ++m_staleHarqFeedback;
                continue;
            }
            if (m_dlHarqInfoList.at(i).m_harqStatus == DlHarqInfo::ACK ||
                itStat->second.at(harqId) == 0)
            { // acknowledgment or process timeout, reset process
                // NS_LOG_DEBUG ("UE" << rnti << " DL harqId " << +harqId << " HARQ-ACK received");
                itStat->second.at(harqId) = 0;                         // release process ID
                for (uint16_t k = 0; k < itRlcPdu->second.size(); k++) // clear RLC buffers
                {
                    itRlcPdu->second.at(harqId).clear();
                }
                continue;
            }
            else if (m_dlHarqInfoList.at(i).m_harqStatus == DlHarqInfo::NACK)
            {
                std::map<uint16_t, DlHarqProcessesDciInfoList_t>::iterator itHarq =
                    m_dlHarqProcessesDciInfoMap.find(rnti);
                if (itHarq == m_dlHarqProcessesDciInfoMap.end())
                {
                    NS_FATAL_ERROR("No DCI/HARQ buffer entry found for UE " << rnti);
                }
                DciInfoElementTdma dciInfoReTx = itHarq->second.at(harqId);
                // NS_LOG_DEBUG ("UE" << rnti << " DL harqId " << +harqId << " HARQ-NACK received,
                // rv " << +dciInfoReTx.m_rv);
                NS_ASSERT(harqId == dciInfoReTx.m_harqProcess);
                // NS_ASSERT(itStat->second.at (harqId) > 0);
                NS_ASSERT(itStat->second.at(harqId) - 1 == dciInfoReTx.m_rv);
                if (dciInfoReTx.m_rv == 3) // maximum number of retx reached -> drop process
                {
                    NS_LOG_INFO("Max number of retransmissions reached -> drop process");
                    itStat->second.at(harqId) = 0;
                    for (uint16_t k = 0; k < (*itRlcPdu).second.size(); k++)
                    {
                        itRlcPdu->second.at(harqId).clear();
                    }
                    continue;
                }

                // (1) Check if the CQI has decreased. If no updated value available, use the same
                // MCS minus 1.
                //                        If CQI is below min threshold, drop process.
                // (2) Calculate new number of symbols it will take to encode at lower MCS.
                //          If this exceeds the total number of symbols, reTX with original
                // parameters.
                //                        If exceeds remaining symbols available in this subframe
                //                        (but not total symbols in SF),
                //          update DCI info and try scheduling in next SF.

                /*std::map <uint16_t,uint8_t>::iterator itCqi = m_wbCqiRxed.find (itRlcBuf->m_rnti);
                int cqi;
                int mcsNew;
                if (itCqi != m_wbCqiRxed.end ())
                {
                        cqi = itCqi->second;
                        if (cqi == 0)
                        {
                                NS_LOG_INFO ("CQI for reTX is below threshhold. Drop process");
                                itStat->second.at (harqId) = 0;
                                for (uint16_t k = 0; k < (*itRlcPdu).second.size (); k++)
                                {
                                        itRlcPdu->second.at (harqId).clear ();
                                }
                                continue;
                        }
                        else
                        {
                                mcsNew = m_amc->GetMcsFromCqi (cqi);  // get MCS
                        }
                }
                else
                {
                        if(dciInfoReTx.m_mcs > 0)
                        {
                                mcsNew = dciInfoReTx.m_mcs - 1;
                        }
                        else
                        {
                                mcsNew = dciInfoReTx.m_mcs;
                        }
                }
                // compute number of symbols required
                unsigned numSymReq;
                if (mcsNew < dciInfoReTx.m_mcs)
                {
                        numSymReq = m_amc->GetNumSymbolsFromTbsMcs (dciInfoReTx.m_tbSize, mcsNew);
                        while (numSymReq < symAvail && mcsNew < dciInfoReTx.m_mcs);
                        {
                                mcsNew++;
                                numSymReq = m_amc->GetNumSymbolsFromTbsMcs (dciInfoReTx.m_tbSize,
                mcsNew);
                        }
                        mcsNew--;
                        numSymReq = m_amc->GetNumSymbolsFromTbsMcs (dciInfoReTx.m_tbSize, mcsNew);
                }
                if (numSymReq <= (m_phyMacConfig->GetSymbolsPerSubframe () - resvCtrl))
                {   // not enough symbols to encode TB at required MCS, attempt in later SF
                        dlInfoListUntxed.push_back (m_dlHarqInfoList.at (i));
                        continue;
                }*/

                // allocate retx if enough symbols are available
                if (RetxFits(rnti, dciInfoReTx.m_numSym, symAvail))
                {
                    symAvail -= dciInfoReTx.m_numSym;
                    dciInfoReTx.m_symStart = symIdx;
                    symIdx += dciInfoReTx.m_numSym;
                    NS_ASSERT(symIdx <= m_phyMacConfig->GetSymbPerSlot() -
                                            m_phyMacConfig->GetUlCtrlSymbols());
                    dciInfoReTx.m_rv++;
                    dciInfoReTx.m_ndi = 0;
                    itHarq->second.at(harqId) = dciInfoReTx;
                    itStat->second.at(harqId) = itStat->second.at(harqId) + 1;
                    TtiAllocInfo ttiInfo(ttiIdx++,
                                         TtiAllocInfo::DL_slotAllocInfo,
                                         TtiAllocInfo::CTRL_DATA,
                                         itUeInfo->first);
                    ttiInfo.m_dci = dciInfoReTx;
                    NS_LOG_DEBUG("UE" << dciInfoReTx.m_rnti << " gets DL OFDM symbols "
                                      << +dciInfoReTx.m_symStart << "-"
                                      << +(dciInfoReTx.m_symStart + dciInfoReTx.m_numSym - 1)
                                      << " tbs " << dciInfoReTx.m_tbSize << " harqId "
                                      << +dciInfoReTx.m_harqProcess << " harqId "
                                      << +dciInfoReTx.m_harqProcess << " rv " << +dciInfoReTx.m_rv
                                      << " in frame " << ret.m_sfnSf.m_frameNum << " subframe "
                                      << +ret.m_sfnSf.m_sfNum << " slot " << +ret.m_sfnSf.m_slotNum
                                      << " RETX");

                    std::map<uint16_t, DlHarqRlcPduList_t>::iterator itRlcList =
                        m_dlHarqProcessesRlcPduMap.find(rnti);
                    if (itRlcList == m_dlHarqProcessesRlcPduMap.end())
                    {
                        NS_FATAL_ERROR("Unable to find RlcPdcList in HARQ buffer for RNTI "
                                       << rnti);
                    }
                    for (uint16_t k = 0;
                         k < (*itRlcList).second.at(dciInfoReTx.m_harqProcess).size();
                         k++)
                    {
                        ttiInfo.m_rlcPduInfo.push_back(
                            (*itRlcList).second.at(dciInfoReTx.m_harqProcess).at(k));
                    }
                    ret.m_slotAllocInfo.m_ttiAllocInfo.push_back(ttiInfo);
                    ret.m_slotAllocInfo.m_numSymAlloc += dciInfoReTx.m_numSym;
                    if (itUeInfo == ueInfo.end())
                    {
                        itUeInfo =
                            ueInfo
                                .insert(
                                    std::pair<uint16_t, struct UeSchedInfo>(rnti, UeSchedInfo()))
                                .first;
                    }
                    itUeInfo->second.m_dlSymbolsRetx = dciInfoReTx.m_numSym;
                }
                else
                {
                    NS_LOG_INFO("No resource for this retx -> buffer it");
                    dlInfoListUntxed.push_back(m_dlHarqInfoList.at(i));
                }
            }
        }

        m_dlHarqInfoList.clear();
        m_dlHarqInfoList = dlInfoListUntxed;

        // Process UL HARQ feedback
        for (uint16_t i = 0; i < m_ulHarqInfoList.size(); i++)
        {
            if (symAvail == 0)
            {
                break; // no symbols left to allocate
            }
            UlHarqInfo harqInfo = m_ulHarqInfoList.at(i);
            uint8_t harqId = harqInfo.m_harqProcessId;
            uint16_t rnti = harqInfo.m_rnti;
            itUeInfo = ueInfo.find(rnti);
            std::map<uint16_t, UlHarqProcessesStatus_t>::iterator itStat =
                m_ulHarqProcessesStatus.find(rnti);
            if (itStat == m_ulHarqProcessesStatus.end())
            {
                // PRISM v2: UE released by this cell (handover). The stock code only logged this
                // and then read the missing entry (undefined behaviour); drop the stale feedback.
                ++m_staleHarqFeedback;
                continue;
            }
            if (harqInfo.m_receptionStatus == UlHarqInfo::Ok || itStat->second.at(harqId) == 0)
            {
                // NS_LOG_DEBUG ("UE" << rnti << " UL harqId " << +harqInfo.m_harqProcessId << "
                // HARQ-ACK received");
                if (itStat != m_ulHarqProcessesStatus.end())
                {
                    itStat->second.at(harqId) = 0; // release process ID
                }
            }
            else if (harqInfo.m_receptionStatus == UlHarqInfo::NotOk)
            {
                std::map<uint16_t, UlHarqProcessesDciInfoList_t>::iterator itHarq =
                    m_ulHarqProcessesDciInfoMap.find(rnti);
                if (itHarq == m_ulHarqProcessesDciInfoMap.end())
                {
                    ++m_staleHarqFeedback; // released UE (handover): drop the stale feedback
                    continue;
                }
                // retx correspondent block: retrieve the UL-DCI
                DciInfoElementTdma dciInfoReTx = itHarq->second.at(harqId);
                // NS_LOG_DEBUG ("UE" << rnti << " UL harqId " << +harqInfo.m_harqProcessId << "
                // HARQ-NACK received, rv " << +dciInfoReTx.m_rv);
                NS_ASSERT(harqId == dciInfoReTx.m_harqProcess);
                NS_ASSERT(itStat->second.at(harqId) > 0);
                NS_ASSERT(itStat->second.at(harqId) - 1 == dciInfoReTx.m_rv);
                if (dciInfoReTx.m_rv == 3)
                {
                    NS_LOG_INFO("Max number of retransmissions reached (UL)-> drop process");
                    itStat->second.at(harqId) = 0;
                    continue;
                }

                if (RetxFits(rnti, dciInfoReTx.m_numSym, symAvail))
                {
                    symAvail -= dciInfoReTx.m_numSym;
                    dciInfoReTx.m_symStart = symIdx;
                    symIdx += dciInfoReTx.m_numSym;
                    NS_ASSERT(symIdx <= m_phyMacConfig->GetSymbPerSlot() -
                                            m_phyMacConfig->GetUlCtrlSymbols());
                    dciInfoReTx.m_rv++;
                    dciInfoReTx.m_ndi = 0;
                    itStat->second.at(harqId) = itStat->second.at(harqId) + 1;
                    itHarq->second.at(harqId) = dciInfoReTx;
                    TtiAllocInfo ttiInfo(ttiIdx++,
                                         TtiAllocInfo::UL_slotAllocInfo,
                                         TtiAllocInfo::CTRL_DATA,
                                         rnti);
                    ttiInfo.m_dci = dciInfoReTx;
                    NS_LOG_DEBUG("UE" << dciInfoReTx.m_rnti << " gets UL OFDM symbols "
                                      << +dciInfoReTx.m_symStart << "-"
                                      << +(dciInfoReTx.m_symStart + dciInfoReTx.m_numSym - 1)
                                      << " tbs " << dciInfoReTx.m_tbSize << " harqId "
                                      << +dciInfoReTx.m_harqProcess << " rv " << +dciInfoReTx.m_rv
                                      << " in frame " << ret.m_sfnSf.m_frameNum << " subframe "
                                      << +ret.m_sfnSf.m_sfNum << " slot " << +ret.m_sfnSf.m_slotNum
                                      << " RETX");
                    ret.m_slotAllocInfo.m_ttiAllocInfo.push_back(ttiInfo);
                    ret.m_slotAllocInfo.m_numSymAlloc += dciInfoReTx.m_numSym;
                    if (itUeInfo == ueInfo.end())
                    {
                        itUeInfo =
                            ueInfo
                                .insert(
                                    std::pair<uint16_t, struct UeSchedInfo>(rnti, UeSchedInfo()))
                                .first;
                    }
                    itUeInfo->second.m_ulSymbolsRetx = dciInfoReTx.m_numSym;
                }
                else
                {
                    ulInfoListUntxed.push_back(m_ulHarqInfoList.at(i));
                }
            }
        }

        m_ulHarqInfoList.clear();
        m_ulHarqInfoList = ulInfoListUntxed;
    }

    // ********************* END OF HARQ SECTION, START OF NEW DATA SCHEDULING *********************
    // //

    // get info on active DL flows
    if (symAvail > 0 && !m_ulOnly) // remaining symbols in current subframe after HARQ retx sched
    {
        for (itRlcBuf = m_rlcBufferReq.begin(); itRlcBuf != m_rlcBufferReq.end(); itRlcBuf++)
        {
            itUeInfo = ueInfo.find(itRlcBuf->m_rnti);
            //      if (itUeInfo != ueInfo.end () && itUeInfo->second.m_dlSymbols > 0)
            //      {
            //          continue;
            //      }

            if ((((*itRlcBuf).m_rlcTransmissionQueueSize > 0) ||
                 ((*itRlcBuf).m_rlcRetransmissionQueueSize > 0) ||
                 ((*itRlcBuf).m_rlcStatusPduSize > 0)))
            {
                NS_LOG_INFO(this << " User " << itRlcBuf->m_rnti << " LC "
                                 << (uint16_t)itRlcBuf->m_logicalChannelIdentity
                                 << " is active, status  " << (*itRlcBuf).m_rlcStatusPduSize
                                 << " retx " << (*itRlcBuf).m_rlcRetransmissionQueueSize << " tx "
                                 << (*itRlcBuf).m_rlcTransmissionQueueSize);
                std::map<uint16_t, uint8_t>::iterator itCqi = m_wbCqiRxed.find(itRlcBuf->m_rnti);
                uint8_t cqi = 0;
                if (itCqi != m_wbCqiRxed.end())
                {
                    cqi = itCqi->second;
                }
                else // no CQI available
                {
                    NS_LOG_INFO(this << " UE " << itRlcBuf->m_rnti << " does not have DL-CQI");
                    cqi = 1; // lowest value for trying a transmission
                }
                if (cqi != 0 ||
                    m_fixedMcsDl) // CQI == 0 means "out of range" (see table 7.2.3-1 of 36.213)
                {
                    if (itUeInfo == ueInfo.end())
                    {
                        nFlowsDl++; // for simplicity, all RLC LCs are considered as a single flow
                        itUeInfo =
                            ueInfo
                                .insert(std::pair<uint16_t, struct UeSchedInfo>(itRlcBuf->m_rnti,
                                                                                UeSchedInfo()))
                                .first;
                    }
                    else if (itUeInfo->second.m_maxDlBufSize == 0)
                    {
                        nFlowsDl++;
                    }

                    if (m_fixedMcsDl)
                    {
                        itUeInfo->second.m_dlMcs = m_mcsDefaultDl;
                    }
                    else
                    {
                        itUeInfo->second.m_dlMcs = m_amc->GetMcsFromCqi(cqi); // get MCS
                        int sl = SliceOf(itRlcBuf->m_rnti);
                        if (UrllcBackoff() > 0 && sl >= 0 &&
                            prism::SliceRegistry::Get().slices[sl].type == "URLLC")
                        {
                            itUeInfo->second.m_dlMcs = static_cast<uint8_t>(
                                std::max(0, int(itUeInfo->second.m_dlMcs) - UrllcBackoff()));
                        }
                    }

                    // temporarily store the TX queue size
                    if (itRlcBuf->m_rlcStatusPduSize > 0)
                    {
                        RlcPduInfo newRlcStatusPdu;
                        newRlcStatusPdu.m_lcid = itRlcBuf->m_logicalChannelIdentity;
                        newRlcStatusPdu.m_size += itRlcBuf->m_rlcStatusPduSize + m_subHdrSize;
                        itUeInfo->second.m_rlcPduInfo.push_back(newRlcStatusPdu);
                        itUeInfo->second.m_maxDlBufSize +=
                            newRlcStatusPdu.m_size; // add to total DL buffer size
                    }

                    RlcPduInfo newRlcEl;
                    newRlcEl.m_lcid = itRlcBuf->m_logicalChannelIdentity;
                    if (itRlcBuf->m_rlcRetransmissionQueueSize > 0)
                    {
                        newRlcEl.m_size = itRlcBuf->m_rlcRetransmissionQueueSize;
                    }
                    else if (itRlcBuf->m_rlcTransmissionQueueSize > 0)
                    {
                        newRlcEl.m_size = itRlcBuf->m_rlcTransmissionQueueSize;
                    }

                    if (newRlcEl.m_size > 0)
                    {
                        if (newRlcEl.m_size < 8)
                        {
                            newRlcEl.m_size = 8;
                        }
                        newRlcEl.m_size += m_rlcHdrSize + m_subHdrSize + 10;
                        itUeInfo->second.m_rlcPduInfo.push_back(newRlcEl);
                        itUeInfo->second.m_maxDlBufSize +=
                            newRlcEl.m_size; // add to total DL buffer size
                    }
                }
                else
                { // SINR out of range, don't schedule for DL
                    NS_LOG_INFO("*** RNTI " << itRlcBuf->m_rnti
                                            << " DL-CQI out of range, skipping allocation");
                }
            }
        }
    }

    // get info on active UL flows
    if (symAvail > 0 && !m_dlOnly) // remaining symbols in future UL subframe after HARQ retx sched
    {
        std::map<uint16_t, uint32_t>::iterator ceBsrIt;
        for (ceBsrIt = m_ceBsrRxed.begin(); ceBsrIt != m_ceBsrRxed.end(); ceBsrIt++)
        {
            if (ceBsrIt->second > 0) // UL buffer size > 0
            {
                std::map<uint16_t, struct UlCqiMapElem>::iterator itCqi =
                    m_ueUlCqi.find(ceBsrIt->first);
                int cqi = 0;
                uint8_t mcs{0};
                if (itCqi == m_ueUlCqi.end()) // no cqi info for this UE
                {
                    NS_LOG_INFO(this << " UE " << ceBsrIt->first << " does not have UL-CQI");
                    cqi = 1;
                    mcs = 0;
                }
                else
                {
                    cqi = 0;
                    SpectrumValue specVals(
                        MmWaveSpectrumValueHelper::GetSpectrumModel(m_phyMacConfig));
                    Values::iterator specIt = specVals.ValuesBegin();
                    for (uint32_t ichunk = 0; ichunk < m_phyMacConfig->GetNumRb(); ichunk++)
                    {
                        NS_ASSERT(specIt != specVals.ValuesEnd());
                        *specIt = itCqi->second.m_ueUlCqi.at(ichunk); // sinrLin;
                        specIt++;
                    }

                    cqi = m_amc->CreateCqiFeedbackWbTdma(specVals, mcs);

                    if (cqi == 0 && !m_fixedMcsUl) // out of range (SINR too low)
                    {
                        NS_LOG_INFO("*** RNTI "
                                    << ceBsrIt->first
                                    << " UL-CQI out of range, skipping allocation in UL");
                        continue; // do not allocate UE in uplink
                    }
                }
                itUeInfo = ueInfo.find(ceBsrIt->first);
                if (itUeInfo == ueInfo.end())
                {
                    itUeInfo = ueInfo
                                   .insert(std::pair<uint16_t, struct UeSchedInfo>(ceBsrIt->first,
                                                                                   UeSchedInfo()))
                                   .first;
                    nFlowsUl++;
                }
                else if (itUeInfo->second.m_maxUlBufSize == 0)
                {
                    nFlowsUl++;
                }
                if (m_fixedMcsUl)
                {
                    itUeInfo->second.m_ulMcs = m_mcsDefaultUl;
                }
                else
                {
                    itUeInfo->second.m_ulMcs = mcs; // m_amc->GetMcsFromCqi (cqi);  // get MCS
                }
                itUeInfo->second.m_maxUlBufSize = ceBsrIt->second + m_rlcHdrSize + m_subHdrSize + 8;
            }
        }
    }

    int nFlowsTot = nFlowsDl + nFlowsUl;
    if (ueInfo.size() == 0) // No new data to schedule: only UL CTRL left to schedule, then
                            // scheduling operations are over
    {
        ReportSlot(ueInfo);
        // Add TTI for UL control at the end of the slot
        TtiAllocInfo ulCtrlTti(ttiIdx, TtiAllocInfo::UL_slotAllocInfo, TtiAllocInfo::CTRL, 0);
        ulCtrlTti.m_dci.m_numSym = 1;
        ulCtrlTti.m_dci.m_symStart = m_phyMacConfig->GetSymbPerSlot() - 1;
        ret.m_slotAllocInfo.m_ttiAllocInfo.push_back(ulCtrlTti);
        PlaceDelayCriticalFirst(ret);
        m_macSchedSapUser->SchedConfigInd(ret);
        return;
    }

    // compute requested num slots and TB size based on MCS and DL buffer size
    // final allocated slots may be less
    int totDlSymReq = 0;
    int totUlSymReq = 0;
    for (itUeInfo = ueInfo.begin(); itUeInfo != ueInfo.end(); itUeInfo++)
    {
        unsigned dlTbSize = 0;
        unsigned ulTbSize = 0;
        if (itUeInfo->second.m_maxDlBufSize > 0)
        {
            itUeInfo->second.m_maxDlSymbols = CalcMinTbSizeNumSym(itUeInfo->second.m_dlMcs,
                                                                  itUeInfo->second.m_maxDlBufSize,
                                                                  dlTbSize);
            itUeInfo->second.m_maxDlBufSize = dlTbSize;
            if (m_fixedTti)
            {
                itUeInfo->second.m_maxDlSymbols =
                    ceil((double)itUeInfo->second.m_maxDlSymbols / (double)m_symPerSlot) *
                    m_symPerSlot; // round up to nearest sym per TTI
            }
            totDlSymReq += itUeInfo->second.m_maxDlSymbols;
        }
        if (itUeInfo->second.m_maxUlBufSize > 0)
        {
            itUeInfo->second.m_maxUlSymbols =
                CalcMinTbSizeNumSym(itUeInfo->second.m_ulMcs,
                                    itUeInfo->second.m_maxUlBufSize + 10,
                                    ulTbSize);
            itUeInfo->second.m_maxUlBufSize = ulTbSize;
            if (m_fixedTti)
            {
                itUeInfo->second.m_maxUlSymbols =
                    ceil((double)itUeInfo->second.m_maxUlSymbols / (double)m_symPerSlot) *
                    m_symPerSlot; // round up to nearest sym per TTI
            }
            totUlSymReq += itUeInfo->second.m_maxUlSymbols;
        }
    }

    std::map<uint16_t, struct UeSchedInfo>::iterator itUeInfoStart;
    if (m_nextRnti != 0) // start with RNTI at which the scheduler left off
    {
        itUeInfoStart = ueInfo.find(m_nextRnti);
        if (itUeInfoStart == ueInfo.end())
        {
            itUeInfoStart = ueInfo.begin();
        }
    }
    else // start with first active RNTI
    {
        itUeInfoStart = ueInfo.begin();
    }
    itUeInfo = itUeInfoStart;

    // divide OFDM symbols evenly between active UEs, which are then evenly divided between DL and
    // UL flows (SHARED policy); otherwise split by slice
    if (nFlowsTot > 0 && prism::SliceRegistry::Get().policy != prism::Policy::SHARED)
    {
        AllocateBySlice(ueInfo, symAvail);
        itUeInfo = itUeInfoStart;
        itUeInfo++;
        if (itUeInfo == ueInfo.end())
        {
            itUeInfo = ueInfo.begin();
        }
    }
    else if (nFlowsTot > 0)
    {
        int remSym = totDlSymReq + totUlSymReq;
        if (remSym > symAvail)
        {
            remSym = symAvail;
        }

        int nSymPerFlow0 = remSym / nFlowsTot; // initial average symbols per non-retx flow
        if (nSymPerFlow0 == 0)                 // minimum of 1
        {
            nSymPerFlow0 = 1;
        }
        if (m_fixedTti)
        {
            nSymPerFlow0 = ceil((double)nSymPerFlow0 / (double)m_symPerSlot) *
                           m_symPerSlot; // round up to nearest sym per TTI
        }
        bool allocated = true; // someone got allocated
        while (remSym > 0 && allocated)
        {
            allocated = false; // additional symbols allocated to this RNTI in this iteration
            int nRemSymPerFlow = remSym / nFlowsTot;
            if (nRemSymPerFlow == 0)
            {
                nRemSymPerFlow = 1;
            }
            if (m_fixedTti)
            {
                nRemSymPerFlow = ceil((double)nRemSymPerFlow / (double)m_symPerSlot) *
                                 m_symPerSlot; // round up to nearest sym per TTI
            }
            while (remSym > 0)
            {
                int addSym = 0;
                // deficit = difference between requested and allocated symbols
                int deficit = itUeInfo->second.m_maxDlSymbols - itUeInfo->second.m_dlSymbols;
                NS_ASSERT(deficit >= 0);
                if (m_fixedTti)
                {
                    deficit = ceil((double)deficit / (double)m_symPerSlot) *
                              m_symPerSlot; // round up to nearest sym per TTI
                }
                if (deficit > 0 && ((itUeInfo->second.m_dlSymbols +
                                     itUeInfo->second.m_dlSymbolsRetx) <= nSymPerFlow0))
                {
                    if (deficit < nRemSymPerFlow)
                    {
                        if (deficit > remSym)
                        {
                            addSym = remSym;
                        }
                        else
                        {
                            addSym = deficit;
                            // add remaining symbols to average
                            nFlowsTot--;
                            int extra = (nRemSymPerFlow - addSym) / nFlowsTot;
                            nSymPerFlow0 += extra;   // add extra to average symbols
                            nRemSymPerFlow += extra; // add extra to average symbols
                        }
                    }
                    else
                    {
                        if (nRemSymPerFlow > remSym)
                        {
                            addSym = remSym;
                        }
                        else
                        {
                            addSym = nRemSymPerFlow;
                        }
                    }
                    allocated = true;
                }
                itUeInfo->second.m_dlSymbols += addSym;
                remSym -= addSym;
                NS_ASSERT(remSym >= 0);

                addSym = 0;
                // deficit = difference between requested and allocated symbols
                deficit = itUeInfo->second.m_maxUlSymbols - itUeInfo->second.m_ulSymbols;
                NS_ASSERT(deficit >= 0);
                if (m_fixedTti)
                {
                    deficit = ceil((double)deficit / (double)m_symPerSlot) *
                              m_symPerSlot; // round up to nearest sym per TTI
                }
                if (m_fixedTti)
                {
                    nRemSymPerFlow = ceil((double)nRemSymPerFlow / (double)m_symPerSlot) *
                                     m_symPerSlot; // round up to nearest sym per TTI
                }
                if (remSym > 0 && deficit > 0 &&
                    ((itUeInfo->second.m_ulSymbols + itUeInfo->second.m_ulSymbolsRetx) <=
                     nSymPerFlow0))
                {
                    if (deficit < nRemSymPerFlow)
                    {
                        // add remaining symbols to average
                        if (deficit > remSym)
                        {
                            addSym = remSym;
                        }
                        else
                        {
                            addSym = deficit;
                            // add remaining symbols to average
                            nFlowsTot--;
                            int extra = (nRemSymPerFlow - addSym) / nFlowsTot;
                            nSymPerFlow0 += extra;   // add extra to average symbols
                            nRemSymPerFlow += extra; // add extra to average symbols
                        }
                    }
                    else
                    {
                        if (nRemSymPerFlow > remSym)
                        {
                            addSym = remSym;
                        }
                        else
                        {
                            addSym = nRemSymPerFlow;
                        }
                        allocated = true;
                    }
                }
                itUeInfo->second.m_ulSymbols += addSym;
                remSym -= addSym;
                NS_ASSERT(remSym >= 0);

                itUeInfo++;
                if (itUeInfo == ueInfo.end())
                { // loop around to first RNTI in map
                    itUeInfo = ueInfo.begin();
                }
                if (itUeInfo == itUeInfoStart)
                { // break when looped back to initial RNTI or no symbols remain
                    break;
                }
            }
        }
    }

    m_nextRnti = itUeInfo->first;
    ReportSlot(ueInfo);

    // create DCI elements and assign symbol indices
    // such that all DL slots are contiguous (at beginning of subframe)
    // and all UL slots are contiguous (at end of subframe)
    // Placement order: RNTI rotation starting at itUeInfoStart. With slicing enabled, UEs of
    // delay-critical slices are placed first so their data is at the start of the slot.
    std::vector<std::map<uint16_t, struct UeSchedInfo>::iterator> placement;
    {
        auto it = itUeInfoStart;
        do
        {
            placement.push_back(it);
            if (++it == ueInfo.end())
            {
                it = ueInfo.begin();
            }
        } while (it != itUeInfoStart);
        auto& reg = prism::SliceRegistry::Get();
        if (reg.policy != prism::Policy::SHARED)
        {
            std::stable_partition(placement.begin(), placement.end(), [&](const auto& x) {
                int s = SliceOf(x->first);
                return s >= 0 && reg.slices[s].delayCritical;
            });
        }
    }

    // ulSymIdx -= totUlSymActual; // symbols reserved for control at end of subframe before UL ctrl
    NS_ASSERT(symIdx > 0); // Should be at least 1, as the DL CTRL TTI at the beginning of the slot
                           // should have been scheduled already
    for (auto placedUe : placement)
    {
        itUeInfo = placedUe;
        UeSchedInfo& ueSchedInfo = itUeInfo->second;
        if (ueSchedInfo.m_dlSymbols > 0)
        {
            DciInfoElementTdma dci;
            dci.m_rnti = itUeInfo->first;
            dci.m_format = 0;
            dci.m_symStart = symIdx;
            dci.m_numSym = ueSchedInfo.m_dlSymbols;
            symIdx += ueSchedInfo.m_dlSymbols;
            dci.m_ndi = 1;
            dci.m_mcs = ueSchedInfo.m_dlMcs;
            dci.m_tbSize = m_amc->CalculateTbSize(dci.m_mcs, dci.m_numSym);
            /*while (dci.m_tbSize > m_phyMacConfig->GetMaxTbSize () && dci.m_mcs > 0)
            {
                    dci.m_mcs--;
                    dci.m_tbSize = m_amc->CalculateTbSize (dci.m_mcs, dci.m_numSym) / 8;
            }*/
            NS_ASSERT(symIdx <=
                      m_phyMacConfig->GetSymbPerSlot() - m_phyMacConfig->GetUlCtrlSymbols());
            dci.m_rv = 0;
            dci.m_harqProcess = UpdateDlHarqProcessId(itUeInfo->first);
            NS_ASSERT(dci.m_harqProcess < m_phyMacConfig->GetNumHarqProcess());
            NS_LOG_DEBUG("UE" << itUeInfo->first << " DL harqId " << +dci.m_harqProcess
                              << " HARQ process assigned");
            TtiAllocInfo ttiInfo(ttiIdx++,
                                 TtiAllocInfo::DL_slotAllocInfo,
                                 TtiAllocInfo::CTRL_DATA,
                                 itUeInfo->first);
            ttiInfo.m_dci = dci;
            NS_LOG_DEBUG("UE" << dci.m_rnti << " gets DL OFDM symbols " << +dci.m_symStart << "-"
                              << +(dci.m_symStart + dci.m_numSym - 1) << " tbs " << dci.m_tbSize
                              << " mcs " << +dci.m_mcs << " harqId " << +dci.m_harqProcess << " rv "
                              << +dci.m_rv << " in frame " << ret.m_sfnSf.m_frameNum << " subframe "
                              << +ret.m_sfnSf.m_sfNum << " slot " << +ret.m_sfnSf.m_slotNum);

            if (m_harqOn == true)
            { // store DCI for HARQ buffer
                std::map<uint16_t, DlHarqProcessesDciInfoList_t>::iterator itDciInfo =
                    m_dlHarqProcessesDciInfoMap.find(dci.m_rnti);
                if (itDciInfo == m_dlHarqProcessesDciInfoMap.end())
                {
                    NS_FATAL_ERROR("Unable to find RNTI entry in DCI HARQ buffer for RNTI "
                                   << dci.m_rnti);
                }
                (*itDciInfo).second.at(dci.m_harqProcess) = dci;
                // refresh timer
                std::map<uint16_t, DlHarqProcessesTimer_t>::iterator itHarqTimer =
                    m_dlHarqProcessesTimer.find(dci.m_rnti);
                if (itHarqTimer == m_dlHarqProcessesTimer.end())
                {
                    NS_FATAL_ERROR("Unable to find HARQ timer for RNTI " << (uint16_t)dci.m_rnti);
                }
                (*itHarqTimer).second.at(dci.m_harqProcess) = 0;
            }

            // distribute bytes between active RLC queues
            unsigned numLc = ueSchedInfo.m_rlcPduInfo.size();
            unsigned bytesRem = dci.m_tbSize;
            unsigned numFulfilled = 0;
            uint16_t avgPduSize = bytesRem / numLc;
            // first for loop computes extra to add to average if some flows are less than average
            for (unsigned i = 0; i < ueSchedInfo.m_rlcPduInfo.size(); i++)
            {
                if (ueSchedInfo.m_rlcPduInfo[i].m_size < avgPduSize)
                {
                    bytesRem -= ueSchedInfo.m_rlcPduInfo[i].m_size;
                    numFulfilled++;
                }
            }

            if (numFulfilled < ueSchedInfo.m_rlcPduInfo.size())
            {
                avgPduSize = bytesRem / (ueSchedInfo.m_rlcPduInfo.size() - numFulfilled);
            }

            for (unsigned i = 0; i < ueSchedInfo.m_rlcPduInfo.size(); i++)
            {
                if (ueSchedInfo.m_rlcPduInfo[i].m_size > avgPduSize)
                {
                    ueSchedInfo.m_rlcPduInfo[i].m_size = avgPduSize;
                }
                // else tbSize equals RLC queue size
                NS_ASSERT(ueSchedInfo.m_rlcPduInfo[i].m_size > 0);
                /*for (itRlcBuf = m_rlcBufferReq.begin (); itRlcBuf != m_rlcBufferReq.end ();
                itRlcBuf++)
                {
                        if(itRlcBuf->m_rnti == itUeInfo->first)
                        {
                                if(itRlcBuf->m_rlcTransmissionQueueSize == 0)
                                {
                                        NS_FATAL_ERROR ("LC is scheduled but RLC buffer == 0");
                                }
                        }
                }*/
                // update RLC buffer info with expected queue size after scheduling
                UpdateDlRlcBufferInfo(itUeInfo->first,
                                      ueSchedInfo.m_rlcPduInfo[i].m_lcid,
                                      ueSchedInfo.m_rlcPduInfo[i].m_size - m_subHdrSize);
                ttiInfo.m_rlcPduInfo.push_back(ueSchedInfo.m_rlcPduInfo[i]);
                if (m_harqOn == true)
                {
                    // store RLC PDU list for HARQ
                    std::map<uint16_t, DlHarqRlcPduList_t>::iterator itRlcPdu =
                        m_dlHarqProcessesRlcPduMap.find(dci.m_rnti);
                    if (itRlcPdu == m_dlHarqProcessesRlcPduMap.end())
                    {
                        NS_FATAL_ERROR("Unable to find RlcPdcList in HARQ buffer for RNTI "
                                       << dci.m_rnti);
                    }
                    (*itRlcPdu).second.at(dci.m_harqProcess).push_back(ueSchedInfo.m_rlcPduInfo[i]);
                }
            }
            // reorder/reindex slots to maintain DL before UL slot order
            bool reordered = false;
            std::deque<TtiAllocInfo>::iterator itTti = ret.m_slotAllocInfo.m_ttiAllocInfo.begin();
            for (unsigned iTti = 0; iTti < ret.m_slotAllocInfo.m_ttiAllocInfo.size(); iTti++)
            {
                if (ret.m_slotAllocInfo.m_ttiAllocInfo[iTti].m_tddMode ==
                    TtiAllocInfo::UL_slotAllocInfo)
                {
                    ttiInfo.m_ttiIdx = ret.m_slotAllocInfo.m_ttiAllocInfo[iTti].m_ttiIdx;
                    ttiInfo.m_dci.m_symStart =
                        ret.m_slotAllocInfo.m_ttiAllocInfo[iTti].m_dci.m_symStart;
                    ret.m_slotAllocInfo.m_ttiAllocInfo.insert(itTti, ttiInfo);
                    for (unsigned jTti = iTti + 1; jTti < ret.m_slotAllocInfo.m_ttiAllocInfo.size();
                         jTti++)
                    {
                        ret.m_slotAllocInfo.m_ttiAllocInfo[jTti]
                            .m_ttiIdx++; // increase indices of UL slots
                        ret.m_slotAllocInfo.m_ttiAllocInfo[jTti].m_dci.m_symStart =
                            ret.m_slotAllocInfo.m_ttiAllocInfo[jTti - 1].m_dci.m_symStart +
                            ret.m_slotAllocInfo.m_ttiAllocInfo[jTti - 1].m_dci.m_numSym;
                    }
                    reordered = true;
                    break;
                }
                itTti++;
            }
            if (!reordered)
            {
                ret.m_slotAllocInfo.m_ttiAllocInfo.push_back(ttiInfo);
            }
            ret.m_slotAllocInfo.m_numSymAlloc += dci.m_numSym;
        }

        // UL DCI applies to subframe i+Tsched
        if (ueSchedInfo.m_ulSymbols > 0)
        {
            DciInfoElementTdma dci;
            dci.m_rnti = itUeInfo->first;
            dci.m_format = 1;
            NS_ASSERT(symIdx <=
                      m_phyMacConfig->GetSymbPerSlot() - m_phyMacConfig->GetUlCtrlSymbols());
            dci.m_numSym = ueSchedInfo.m_ulSymbols;
            dci.m_symStart = symIdx;
            symIdx += ueSchedInfo.m_ulSymbols;
            dci.m_mcs = ueSchedInfo.m_ulMcs;
            dci.m_ndi = 1;
            dci.m_tbSize = m_amc->CalculateTbSize(dci.m_mcs, dci.m_numSym);
            dci.m_harqProcess = UpdateUlHarqProcessId(itUeInfo->first);
            NS_LOG_DEBUG("UE" << itUeInfo->first << " UL harqId " << +dci.m_harqProcess
                              << " HARQ process assigned");
            NS_ASSERT(dci.m_harqProcess < m_phyMacConfig->GetNumHarqProcess());

            TtiAllocInfo ttiInfo(ttiIdx++,
                                 TtiAllocInfo::UL_slotAllocInfo,
                                 TtiAllocInfo::CTRL_DATA,
                                 itUeInfo->first);
            ttiInfo.m_dci = dci;

            NS_LOG_DEBUG("UE" << dci.m_rnti << " gets UL OFDM symbols " << +dci.m_symStart << "-"
                              << +(dci.m_symStart + dci.m_numSym - 1) << " tbs " << dci.m_tbSize
                              << " mcs " << +dci.m_mcs << " harqId " << +dci.m_harqProcess << " rv "
                              << +dci.m_rv << " in frame " << ret.m_sfnSf.m_frameNum << " subframe "
                              << +ret.m_sfnSf.m_sfNum << " slot " << +ret.m_sfnSf.m_slotNum);

            UpdateUlRlcBufferInfo(itUeInfo->first, dci.m_tbSize - m_subHdrSize);
            ret.m_slotAllocInfo.m_ttiAllocInfo.push_back(ttiInfo); // add to front
            ret.m_slotAllocInfo.m_numSymAlloc += dci.m_numSym;
            std::vector<uint16_t> ueChunkMap;
            for (uint32_t i = 0; i < m_phyMacConfig->GetNumRb(); i++)
            {
                ueChunkMap.push_back(dci.m_rnti);
            }
            SfnSf slotSfn = ret.m_slotAllocInfo.m_sfnSf;
            slotSfn.m_symStart =
                dci.m_symStart; // use the start symbol index of the slot because the absolute UL
                                // slot index depends on the future DL allocation
            // insert into allocation map to recall previous allocations upon receiving UL-CQI
            m_ulAllocationMap.insert(std::pair<uint32_t, struct AllocMapElem>(
                slotSfn.Encode(),
                AllocMapElem(ueChunkMap, dci.m_numSym, dci.m_tbSize)));

            if (m_harqOn == true)
            {
                uint8_t harqId = dci.m_harqProcess;
                std::map<uint16_t, UlHarqProcessesDciInfoList_t>::iterator itHarqTbInfo =
                    m_ulHarqProcessesDciInfoMap.find(dci.m_rnti);
                if (itHarqTbInfo == m_ulHarqProcessesDciInfoMap.end())
                {
                    NS_FATAL_ERROR("Unable to find RNTI entry in UL DCI HARQ buffer for RNTI "
                                   << dci.m_rnti);
                }
                (*itHarqTbInfo).second.at(harqId) = dci;
                // Update HARQ process status (RV 0)
                std::map<uint16_t, UlHarqProcessesStatus_t>::iterator itStat =
                    m_ulHarqProcessesStatus.find(dci.m_rnti);
                NS_ASSERT(itStat->second[dci.m_harqProcess] > 0);
                // refresh timer
                std::map<uint16_t, UlHarqProcessesTimer_t>::iterator itHarqTimer =
                    m_ulHarqProcessesTimer.find(dci.m_rnti);
                if (itHarqTimer == m_ulHarqProcessesTimer.end())
                {
                    NS_FATAL_ERROR("Unable to find HARQ timer for RNTI " << (uint16_t)dci.m_rnti);
                }
                (*itHarqTimer).second.at(dci.m_harqProcess) = 0;
            }
        }
    }

    // Add TTI for UL control at the end of the slot
    TtiAllocInfo ulCtrlTti(ttiIdx, TtiAllocInfo::UL_slotAllocInfo, TtiAllocInfo::CTRL, 0);
    ulCtrlTti.m_dci.m_numSym = 1;
    ulCtrlTti.m_dci.m_symStart = m_phyMacConfig->GetSymbPerSlot() - 1;
    ret.m_slotAllocInfo.m_ttiAllocInfo.push_back(ulCtrlTti);

    PlaceDelayCriticalFirst(ret);
    m_macSchedSapUser->SchedConfigInd(ret);
    return;
}

void
SliceAwareMacScheduler::DoSchedUlMacCtrlInfoReq(
    const struct MmWaveMacSchedSapProvider::SchedUlMacCtrlInfoReqParameters& params)
{
    NS_LOG_FUNCTION(this);

    std::map<uint16_t, uint32_t>::iterator it;

    for (unsigned int i = 0; i < params.m_macCeList.size(); i++)
    {
        if (params.m_macCeList.at(i).m_macCeType == MacCeElement::BSR)
        {
            // buffer status report
            // note that this scheduler does not differentiate the
            // allocation according to which LCGs have more/less bytes
            // to send.
            // Hence the BSR of different LCGs are just summed up to get
            // a total queue size that is used for allocation purposes.

            uint32_t buffer = 0;
            for (uint8_t lcg = 0; lcg < 4; ++lcg)
            {
                uint8_t bsrId = params.m_macCeList.at(i).m_macCeValue.m_bufferStatus.at(lcg);
                buffer += BsrId2BufferSize(bsrId);
            }

            uint16_t rnti = params.m_macCeList.at(i).m_rnti;
            it = m_ceBsrRxed.find(rnti);
            if (it == m_ceBsrRxed.end())
            {
                // create the new entry
                m_ceBsrRxed.insert(std::pair<uint16_t, uint32_t>(rnti, buffer));
                NS_LOG_INFO(this << " Insert RNTI " << rnti << " queue " << buffer);
            }
            else
            {
                // update the buffer size value
                (*it).second = buffer;
                NS_LOG_INFO(this << " Update RNTI " << rnti << " queue " << buffer);
            }
        }
    }

    return;
}

void
SliceAwareMacScheduler::DoSchedSetMcs(int mcs)
{
    if (mcs >= 0 && mcs <= 28)
    {
        m_mcsDefaultDl = mcs;
        m_mcsDefaultUl = mcs;
    }
}

bool
SliceAwareMacScheduler::SortRlcBufferReq(
    MmWaveMacSchedSapProvider::SchedDlRlcBufferReqParameters i,
    MmWaveMacSchedSapProvider::SchedDlRlcBufferReqParameters j)
{
    return (i.m_rnti < j.m_rnti);
}

void
SliceAwareMacScheduler::RefreshDlCqiMaps(void)
{
    NS_LOG_FUNCTION(this << m_wbCqiTimers.size());
    // refresh DL CQI P01 Map
    std::map<uint16_t, uint32_t>::iterator itP10 = m_wbCqiTimers.begin();
    while (itP10 != m_wbCqiTimers.end())
    {
        NS_LOG_INFO(this << " P10-CQI for user " << (*itP10).first << " is "
                         << (uint32_t)(*itP10).second << " thr " << (uint32_t)m_cqiTimersThreshold);
        if ((*itP10).second == 0)
        {
            // delete correspondent entries
            std::map<uint16_t, uint8_t>::iterator itMap = m_wbCqiRxed.find((*itP10).first);
            NS_ASSERT_MSG(itMap != m_wbCqiRxed.end(),
                          " Does not find CQI report for user " << (*itP10).first);
            NS_LOG_INFO(this << " P10-CQI exired for user " << (*itP10).first);
            m_wbCqiRxed.erase(itMap);
            std::map<uint16_t, uint32_t>::iterator temp = itP10;
            itP10++;
            m_wbCqiTimers.erase(temp);
        }
        else
        {
            (*itP10).second--;
            itP10++;
        }
    }

    return;
}

void
SliceAwareMacScheduler::RefreshUlCqiMaps(void)
{
    // refresh UL CQI  Map
    std::map<uint16_t, uint32_t>::iterator itUl = m_ueCqiTimers.begin();
    while (itUl != m_ueCqiTimers.end())
    {
        NS_LOG_INFO(this << " UL-CQI for user " << (*itUl).first << " is "
                         << (uint32_t)(*itUl).second << " thr " << (uint32_t)m_cqiTimersThreshold);
        if ((*itUl).second == 0)
        {
            // delete correspondent entries
            std::map<uint16_t, struct UlCqiMapElem>::iterator itMap = m_ueUlCqi.find((*itUl).first);
            NS_ASSERT_MSG(itMap != m_ueUlCqi.end(),
                          " Does not find CQI report for user " << (*itUl).first);
            NS_LOG_INFO(this << " UL-CQI expired for user " << (*itUl).first);
            itMap->second.m_ueUlCqi.clear();
            m_ueUlCqi.erase(itMap);
            std::map<uint16_t, uint32_t>::iterator temp = itUl;
            itUl++;
            m_ueCqiTimers.erase(temp);
        }
        else
        {
            (*itUl).second--;
            itUl++;
        }
    }

    return;
}

void
SliceAwareMacScheduler::UpdateDlRlcBufferInfo(uint16_t rnti, uint8_t lcid, uint16_t size)
{
    NS_LOG_FUNCTION(this);
    std::list<MmWaveMacSchedSapProvider::SchedDlRlcBufferReqParameters>::iterator it;
    for (it = m_rlcBufferReq.begin(); it != m_rlcBufferReq.end(); it++)
    {
        if (((*it).m_rnti == rnti) && ((*it).m_logicalChannelIdentity == lcid))
        {
            NS_LOG_INFO(this << " UE " << rnti << " LC " << (uint16_t)lcid << " txqueue "
                             << (*it).m_rlcTransmissionQueueSize << " retxqueue "
                             << (*it).m_rlcRetransmissionQueueSize << " status "
                             << (*it).m_rlcStatusPduSize << " decrease " << size);
            // Update queues: RLC tx order Status, ReTx, Tx
            // Update status queue
            if (((*it).m_rlcStatusPduSize > 0) && (size >= (*it).m_rlcStatusPduSize))
            {
                (*it).m_rlcStatusPduSize = 0;
            }

            if ((*it).m_rlcRetransmissionQueueSize > 0)
            {
                if ((*it).m_rlcRetransmissionQueueSize <=
                    (unsigned)(size - (*it).m_rlcStatusPduSize))
                {
                    (*it).m_rlcRetransmissionQueueSize = 0;
                }
                else
                {
                    (*it).m_rlcRetransmissionQueueSize -= (size - (*it).m_rlcStatusPduSize);
                }
            }
            else if ((*it).m_rlcTransmissionQueueSize > 0)
            {
                uint32_t rlcOverhead;
                if (lcid == 1)
                {
                    // for SRB1 (using RLC AM) it's better to
                    // overestimate RLC overhead rather than
                    // underestimate it and risk unneeded
                    // segmentation which increases delay
                    rlcOverhead = 4;
                }
                else
                {
                    // minimum RLC overhead due to header
                    rlcOverhead = 2;
                }
                // update transmission queue
                if ((*it).m_rlcTransmissionQueueSize <=
                    (size - rlcOverhead - (*it).m_rlcStatusPduSize))
                {
                    (*it).m_rlcTransmissionQueueSize = 0;
                }
                else
                {
                    (*it).m_rlcTransmissionQueueSize -=
                        (size - rlcOverhead - (*it).m_rlcStatusPduSize);
                }
            }
            return;
        }
    }
}

void
SliceAwareMacScheduler::UpdateUlRlcBufferInfo(uint16_t rnti, uint16_t size)
{
    size = size - 2; // remove the minimum RLC overhead
    std::map<uint16_t, uint32_t>::iterator it = m_ceBsrRxed.find(rnti);
    if (it != m_ceBsrRxed.end())
    {
        NS_LOG_INFO(this << " Update RLC BSR UE " << rnti << " size " << size << " BSR "
                         << (*it).second);
        if ((*it).second >= size)
        {
            (*it).second -= size;
        }
        else
        {
            (*it).second = 0;
        }
    }
    else
    {
        NS_LOG_ERROR(this << " Does not find BSR report info of UE " << rnti);
    }
}

void
SliceAwareMacScheduler::DoCschedCellConfigReq(
    const struct MmWaveMacCschedSapProvider::CschedCellConfigReqParameters& params)
{
    NS_LOG_FUNCTION(this);
    // Read the subset of parameters used
    m_cschedCellConfig = params;
    // m_rachAllocationMap.resize (m_cschedCellConfig.m_ulBandwidth, 0);
    MmWaveMacCschedSapUser::CschedUeConfigCnfParameters cnf;
    cnf.m_result = SUCCESS;
    m_macCschedSapUser->CschedUeConfigCnf(cnf);
    return;
}

void
SliceAwareMacScheduler::DoCschedUeConfigReq(
    const struct MmWaveMacCschedSapProvider::CschedUeConfigReqParameters& params)
{
    NS_LOG_FUNCTION(this << " RNTI " << params.m_rnti << " txMode "
                         << (uint16_t)params.m_transmissionMode);

    if (m_dlHarqProcessesStatus.find(params.m_rnti) == m_dlHarqProcessesStatus.end())
    {
        // m_dlHarqCurrentProcessId.insert (std::pair <uint16_t,uint8_t > (params.m_rnti, 0));
        DlHarqProcessesStatus_t dlHarqPrcStatus;
        dlHarqPrcStatus.resize(m_phyMacConfig->GetNumHarqProcess(), 0);
        m_dlHarqProcessesStatus.insert(
            std::pair<uint16_t, DlHarqProcessesStatus_t>(params.m_rnti, dlHarqPrcStatus));
        DlHarqProcessesTimer_t dlHarqProcessesTimer;
        dlHarqProcessesTimer.resize(m_phyMacConfig->GetNumHarqProcess(), 0);
        m_dlHarqProcessesTimer.insert(
            std::pair<uint16_t, DlHarqProcessesTimer_t>(params.m_rnti, dlHarqProcessesTimer));
        DlHarqProcessesDciInfoList_t dlHarqTbInfoList;
        dlHarqTbInfoList.resize(m_phyMacConfig->GetNumHarqProcess());
        m_dlHarqProcessesDciInfoMap.insert(
            std::pair<uint16_t, DlHarqProcessesDciInfoList_t>(params.m_rnti, dlHarqTbInfoList));
        DlHarqRlcPduList_t dlHarqRlcPduList;
        dlHarqRlcPduList.resize(m_phyMacConfig->GetNumHarqProcess());
        m_dlHarqProcessesRlcPduMap.insert(
            std::pair<uint16_t, DlHarqRlcPduList_t>(params.m_rnti, dlHarqRlcPduList));
    }

    if (m_ulHarqProcessesStatus.find(params.m_rnti) == m_ulHarqProcessesStatus.end())
    {
        //              m_ulHarqCurrentProcessId.insert (std::pair <uint16_t,uint8_t > (rnti, 0));
        UlHarqProcessesStatus_t ulHarqPrcStatus;
        ulHarqPrcStatus.resize(m_phyMacConfig->GetNumHarqProcess(), 0);
        m_ulHarqProcessesStatus.insert(
            std::pair<uint16_t, UlHarqProcessesStatus_t>(params.m_rnti, ulHarqPrcStatus));
        UlHarqProcessesTimer_t ulHarqProcessesTimer;
        ulHarqProcessesTimer.resize(m_phyMacConfig->GetNumHarqProcess(), 0);
        m_ulHarqProcessesTimer.insert(
            std::pair<uint16_t, UlHarqProcessesTimer_t>(params.m_rnti, ulHarqProcessesTimer));
        UlHarqProcessesDciInfoList_t ulHarqTbInfoList;
        ulHarqTbInfoList.resize(m_phyMacConfig->GetNumHarqProcess());
        m_ulHarqProcessesDciInfoMap.insert(
            std::pair<uint16_t, UlHarqProcessesDciInfoList_t>(params.m_rnti, ulHarqTbInfoList));
    }
}

void
SliceAwareMacScheduler::DoCschedLcConfigReq(
    const struct MmWaveMacCschedSapProvider::CschedLcConfigReqParameters& params)
{
    NS_LOG_FUNCTION(this);
    // Not used at this stage (LCs updated by DoSchedDlRlcBufferReq)
    return;
}

void
SliceAwareMacScheduler::DoCschedLcReleaseReq(
    const struct MmWaveMacCschedSapProvider::CschedLcReleaseReqParameters& params)
{
    NS_LOG_FUNCTION(this);
    for (uint16_t i = 0; i < params.m_logicalChannelIdentity.size(); i++)
    {
        std::list<MmWaveMacSchedSapProvider::SchedDlRlcBufferReqParameters>::iterator it =
            m_rlcBufferReq.begin();
        while (it != m_rlcBufferReq.end())
        {
            if (((*it).m_rnti == params.m_rnti) &&
                ((*it).m_logicalChannelIdentity == params.m_logicalChannelIdentity.at(i)))
            {
                it = m_rlcBufferReq.erase(it);
            }
            else
            {
                it++;
            }
        }
    }
    return;
}

void
SliceAwareMacScheduler::DoCschedUeReleaseReq(
    const struct MmWaveMacCschedSapProvider::CschedUeReleaseReqParameters& params)
{
    NS_LOG_FUNCTION(this << " Release RNTI " << params.m_rnti);
    m_rntiSlice.erase(params.m_rnti);
    m_lastUlSlot.erase(params.m_rnti);
    // PRISM v2: HARQ feedback still queued for this RNTI refers to state erased below
    m_dlHarqInfoList.erase(std::remove_if(m_dlHarqInfoList.begin(), m_dlHarqInfoList.end(),
                                          [&](const DlHarqInfo& h) { return h.m_rnti == params.m_rnti; }),
                           m_dlHarqInfoList.end());
    m_ulHarqInfoList.erase(std::remove_if(m_ulHarqInfoList.begin(), m_ulHarqInfoList.end(),
                                          [&](const UlHarqInfo& h) { return h.m_rnti == params.m_rnti; }),
                           m_ulHarqInfoList.end());

    // m_dlHarqCurrentProcessId.erase (params.m_rnti);
    m_dlHarqProcessesStatus.erase(params.m_rnti);
    m_dlHarqProcessesTimer.erase(params.m_rnti);
    m_dlHarqProcessesDciInfoMap.erase(params.m_rnti);
    m_dlHarqProcessesRlcPduMap.erase(params.m_rnti);
    // m_ulHarqCurrentProcessId.erase  (params.m_rnti);
    m_ulHarqProcessesTimer.erase(params.m_rnti);
    m_ulHarqProcessesStatus.erase(params.m_rnti);
    m_ulHarqProcessesDciInfoMap.erase(params.m_rnti);
    m_ceBsrRxed.erase(params.m_rnti);
    std::list<MmWaveMacSchedSapProvider::SchedDlRlcBufferReqParameters>::iterator it =
        m_rlcBufferReq.begin();
    while (it != m_rlcBufferReq.end())
    {
        if ((*it).m_rnti == params.m_rnti)
        {
            NS_LOG_INFO(this << " Erase RNTI " << (*it).m_rnti << " LC "
                             << (uint16_t)(*it).m_logicalChannelIdentity);
            it = m_rlcBufferReq.erase(it);
        }
        else
        {
            it++;
        }
    }
    if (m_nextRntiUl == params.m_rnti)
    {
        m_nextRntiUl = 0;
    }

    if (m_nextRntiDl == params.m_rnti)
    {
        m_nextRntiDl = 0;
    }

    return;
}

} // namespace mmwave

} // namespace ns3
