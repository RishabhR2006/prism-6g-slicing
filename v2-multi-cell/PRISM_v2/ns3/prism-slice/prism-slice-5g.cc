/* PRISM 5G NR multi-tenant slicing scenario (ns-3 mmWave / ns-O-RAN).
 *
 * Radio: FR1 band n78 (3.5 GHz), 100 MHz, 60 kHz SCS (numerology 2, the lowest the mmWave module
 * supports; allowed for n78 data by TS 38.101-1), 64-element gNB array, 3GPP UMi street canyon.
 * EN-DC: `nCells` NR gNBs (v2 default 3, inter-site distance `isd`, on a ring around the LTE
 * anchor; with nCells=1 the gNB is co-located with the anchor exactly as in v1). Each cell carries
 * the full v1 traffic mix on its own UEs, placed within `cellRadius` of their home gNB; UEs attach
 * to the closest gNB and hand over between NR cells (ns-3 Threshold mode, `hoSinrDiff`).
 * Slice contracts are network-wide: v1 per-cell GBR x nCells.
 * --numerology=3 (120 kHz SCS, 0.125 ms slots) is an optional 6G-style short-slot profile.
 * --radioProfile selects a standards-aligned carrier (defaults below; explicit options still win):
 *   v1      n78 3.5 GHz, 100 MHz, numerology 2, 64-QAM MCS table (the v1/v2 campaign carrier)
 *   5g-fr1  n78 3.5 GHz, 100 MHz, numerology 2, 256-QAM MCS table (TS 38.214 table 2)
 *   5g-fr2  n257 28 GHz, 400 MHz (largest NR FR2 channel), numerology 3, 256-QAM, ISD 200 m
 *           dense-urban micro layer (ITU-R M.2412 style)
 *   6g-fr3  7 GHz, 400 MHz DL channel (3GPP Rel-20 6G study assumptions: ~7 GHz, up to 400 MHz
 *           per DL channel), numerology 3 (assumption: 6G numerology is still under study),
 *           256-QAM. A study-phase profile, not a 6G specification.
 * --traffic selects the workload: scenario (the 120 s slicing scenario) or one of the KPI
 * profiles used for the IMT-2020 / IMT-2030 evaluation (kpi.json):
 *   kpi-latency  unloaded: URLLC controllers + 32 B probes every 1 ms, DL and UL
 *                (user-plane latency, reliability, mobility interruption)
 *   kpi-load     full-buffer eMBB (--kpiEmbbUes per cell, --direction dl|ul) next to URLLC
 *                controllers and mMTC reports at --mmtcDensityPerKm2 (5th-percentile user rate,
 *                spectral efficiency, area traffic capacity, URLLC under load, connection density)
 *   kpi-peak     one full-buffer eMBB UE 20 m from each gNB (peak data rate, peak SE)
 * --ueSpeedKmh moves the eMBB-1 UEs (random walk) for the mobility KPIs.
 * --eventScale compresses the scenario's event times (tenant C, flash crowd, IoT storm, URLLC
 * burst) by that factor, so a short run still exercises every event. It is a ROBUSTNESS TEST
 * setting - results of a compressed run are not comparable with the 120 s scenario.
 *
 * Slices (same catalogue as orchestrator/slice_profiles.py) and the 120 s dynamic scenario of
 * orchestrator/ran_slice_sim.py: tenant C joins at 30 s, eMBB flash crowd 40-80 s, IoT storm
 * 60-63 s, URLLC alarm burst 90-92 s, tenant C leaves at 100 s. Traffic from many devices is
 * aggregated onto representative UEs.
 *
 * Policies: shared (unmodified ns-3 round robin) | static | priority | orch (closed loop with the
 * Python orchestrator over two FIFOs, one control period = 100 ms).
 */

#include "slice-aware-mac-scheduler.h"
#include "slice-registry.h"
#include "slice-traffic.h"

#include "ns3/applications-module.h"
#include "ns3/core-module.h"
#include "ns3/internet-module.h"
#include "ns3/mc-ue-net-device.h"
#include "ns3/mmwave-enb-net-device.h"
#include "ns3/mmwave-helper.h"
#include "ns3/mmwave-point-to-point-epc-helper.h"
#include "ns3/mobility-module.h"
#include "ns3/network-module.h"
#include "ns3/point-to-point-helper.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <map>
#include <sstream>

using namespace ns3;
using namespace mmwave;
using prism::SliceRegistry;
using prism::SliceTrafficApp;

NS_LOG_COMPONENT_DEFINE("PrismSlice5g");

namespace
{

struct Bridge
{
    bool enabled = false;
    std::ofstream kpiOut;
    std::ifstream ctrlIn;
};

Bridge g_bridge;
double g_simTime = 120;
double g_eventScale = 1.0;          // < 1 compresses the scenario timeline (robustness testing)
double kEmbb2Start = 30.0;
double kEmbb2Stop = 100.0;

void
ApplyControlLine(const std::string& line)
{
    // "ACTIVE name,name QUOTA name=v name=v"                      (one quota set for every cell)
    // "ACTIVE name,name QUOTA CQ 0 name=v name=v CQ 1 name=v ..."  (per-cell quotas, v2)
    // optional "... PARAM urllcMcsBackoff=v" (v2.2 AI: URLLC link protection for the next period;
    // a line without it restores the --urllcMcsBackoff value)
    auto& reg = SliceRegistry::Get();
    reg.urllcMcsBackoffOverride = -1;
    std::istringstream in(line);
    std::string tok;
    std::string mode;
    int cell = -1;
    bool anyCell = false;
    std::fill(reg.active.begin(), reg.active.end(), false);
    std::fill(reg.quotaSym.begin(), reg.quotaSym.end(), 0.0); // inactive slices hold no quota
    for (auto& q : reg.quotaSymCell)
    {
        std::fill(q.begin(), q.end(), 0.0);
    }
    while (in >> tok)
    {
        if (tok == "ACTIVE" || tok == "QUOTA" || tok == "PARAM")
        {
            mode = tok;
            continue;
        }
        if (tok == "CQ")
        {
            std::string c;
            in >> c;
            char* end = nullptr;
            long v = std::strtol(c.c_str(), &end, 10);
            NS_ABORT_MSG_IF(c.empty() || *end != '\0' || v < 0 || v >= static_cast<long>(reg.nCells),
                            "orchestrator sent an invalid cell index '" << c << "' in: " << line);
            cell = static_cast<int>(v);
            mode = "CQ";
            anyCell = true;
            continue;
        }
        if (mode == "ACTIVE")
        {
            std::istringstream names(tok);
            std::string nm;
            while (std::getline(names, nm, ','))
            {
                int s = reg.SliceIndex(nm);
                if (s >= 0)
                {
                    reg.active[s] = true;
                }
            }
        }
        else if (mode == "QUOTA")
        {
            auto eq = tok.find('=');
            if (eq != std::string::npos)
            {
                int s = reg.SliceIndex(tok.substr(0, eq));
                if (s >= 0)
                {
                    reg.quotaSym[s] = std::stod(tok.substr(eq + 1));
                }
            }
        }
        else if (mode == "PARAM")
        {
            auto eq = tok.find('=');
            NS_ABORT_MSG_IF(eq == std::string::npos || tok.substr(0, eq) != "urllcMcsBackoff",
                            "orchestrator sent an unknown parameter '" << tok << "' in: " << line);
            std::string v = tok.substr(eq + 1);
            char* end = nullptr;
            long b = std::strtol(v.c_str(), &end, 10);
            NS_ABORT_MSG_IF(v.empty() || *end != '\0' || b < 0 || b > 20,
                            "orchestrator sent an invalid URLLC MCS back-off '" << v << "' in: " << line);
            reg.urllcMcsBackoffOverride = static_cast<int>(b);
        }
        else if (mode == "CQ")
        {
            auto eq = tok.find('=');
            if (eq != std::string::npos)
            {
                int s = reg.SliceIndex(tok.substr(0, eq));
                if (s >= 0)
                {
                    reg.quotaSymCell[cell][s] = std::stod(tok.substr(eq + 1));
                }
            }
        }
    }
    reg.perCellQuota = anyCell;
    if (anyCell)
    {
        // network view (windows.jsonl "quota"): mean per-cell quota
        for (size_t s = 0; s < reg.quotaSym.size(); ++s)
        {
            double sum = 0.0;
            for (auto& q : reg.quotaSymCell)
            {
                sum += q[s];
            }
            reg.quotaSym[s] = sum / reg.quotaSymCell.size();
        }
    }
}

void
Exchange(const std::string& msg)
{
    g_bridge.kpiOut << msg << std::endl;
    std::string reply;
    if (!std::getline(g_bridge.ctrlIn, reply))
    {
        NS_FATAL_ERROR("orchestrator bridge closed");
    }
    ApplyControlLine(reply);
}

void
StaticLifecycle(double t)
{
    auto& reg = SliceRegistry::Get();
    for (size_t s = 0; s < reg.slices.size(); ++s)
    {
        reg.active[s] = true;
    }
    int c = reg.SliceIndex("eMBB-2");
    reg.active[c] = (t >= kEmbb2Start - 1e-9 && t < kEmbb2Stop - 1e-9);
}

std::chrono::steady_clock::time_point g_wallStart;

void
ControlTick()
{
    auto& reg = SliceRegistry::Get();
    std::string kpis = reg.CloseWindow();
    double t = Simulator::Now().GetSeconds();
    {
        double wall = std::chrono::duration<double>(std::chrono::steady_clock::now() - g_wallStart).count();
        std::cerr << "progress sim_s=" << t << " wall_s=" << wall << std::endl;
    }
    if (g_bridge.enabled)
    {
        Exchange(kpis);
    }
    else
    {
        StaticLifecycle(t);
    }
    if (t + SliceRegistry::kWindowS <= g_simTime + 1e-9)
    {
        Simulator::Schedule(Seconds(SliceRegistry::kWindowS), &ControlTick);
    }
}

void
InitialControl()
{
    if (g_bridge.enabled)
    {
        Exchange("{\"t\":0,\"kpis\":{}}");
    }
    else
    {
        StaticLifecycle(0.0);
    }
}

std::string
ArgValue(int argc, char* argv[], const std::string& name, const std::string& def)
{
    std::string key = "--" + name + "=";
    std::string val = def;
    for (int i = 1; i < argc; ++i)
    {
        std::string a = argv[i];
        if (a.rfind(key, 0) == 0)
        {
            val = a.substr(key.size()); // the last occurrence wins, as in ns-3's CommandLine
        }
    }
    return val;
}

Vector
RandomInDisc(Ptr<UniformRandomVariable> u, Vector c, double rMin, double rMax, double z)
{
    double r = std::sqrt(u->GetValue(rMin * rMin, rMax * rMax));
    double a = u->GetValue(0, 2 * M_PI);
    return Vector(c.x + r * std::cos(a), c.y + r * std::sin(a), z);
}

/* NR outage accounting from the SINR reports the LTE anchor RRC receives, using the RRC's own
 * rule: a UE is in outage when its best NR cell is below outageDb and leaves it at outageDb + 2 dB.
 * Each NR cell reports separately, so the latest SINR per cell is kept and the best one is used. */
struct OutageStats
{
    uint64_t reports = 0;
    uint64_t outageReports = 0;
    uint64_t entries = 0;
    bool inOutage = false;
    std::map<uint16_t, double> lastDbByCell;
};

std::map<uint64_t, OutageStats> g_outage;
double g_outageDb = -5.0;

void
OnMmWaveSinr(uint64_t imsi, uint16_t cellId, long double sinr)
{
    auto& o = g_outage[imsi];
    o.lastDbByCell[cellId] = sinr > 0 ? 10.0 * std::log10(static_cast<double>(sinr)) : -1e9;
    double db = -1e9;
    for (auto& kv : o.lastDbByCell)
    {
        db = std::max(db, kv.second);
    }
    o.reports++;
    if (!o.inOutage && db < g_outageDb)
    {
        o.inOutage = true;
        o.entries++;
    }
    else if (o.inOutage && db >= g_outageDb + 2.0)
    {
        o.inOutage = false;
    }
    if (o.inOutage)
    {
        o.outageReports++;
    }
}

} // namespace

int
main(int argc, char* argv[])
{
    std::string policy = "shared";
    std::string scenario = "in_contract";
    std::string outDir = ".";
    std::string kpiFifo;
    std::string ctrlFifo;
    double centerFreq = 3.5e9;
    double bandwidth = 100e6;
    double gnbTxPower = 41.0; // dBm, TR 38.802 UMi: 35 dBm/20 MHz scaled to 100 MHz
    double gnbNoiseFigure = 5.0;
    uint32_t gnbAntennas = 64;
    uint32_t ueAntennas = 4;
    double cellRadius = 120.0;
    bool rlcAm = true;
    uint32_t urllcMcsBackoff = 4;
    uint32_t bufferKb = 4096;
    double coreDelayMs = 0.0; // edge UPF: packets enter the RAN without WAN delay
    // representative UEs PER CELL (v2 default 3+9+3+2 = 17 per cell, 51 with 3 cells;
    // v1 used 2+8+2+2 with one cell)
    uint32_t nUrllc = 3, nEmbb1 = 9, nMiot = 3, nEmbb2 = 2;
    uint32_t nCells = 3;     // NR gNBs (v1: 1)
    double isd = 200.0;      // inter-site distance between neighbouring gNBs (m)
    double hoSinrDiff = 3.0; // SINR advantage (dB) that triggers an NR-to-NR handover (ns-3 default)
    uint32_t numerology = 2; // 2 = 60 kHz / 0.25 ms slots (5G n78); 3 = 120 kHz / 0.125 ms (6G-style)
    double perPckToLte = 0.0; // EN-DC split: share of DL PDCP PDUs sent over the LTE leg
    std::string channelModel = "ns3::ThreeGppSpectrumPropagationLossModel";
    // EN-DC fast switching. The NR link of a UE can drop below the outage threshold when its
    // channel condition is redrawn (dynamic blockage). The UE is then moved to the LTE leg. ns-3
    // only moves it back inside ThresholdBasedSecondaryCellHandover, which the "NoAuto" mode
    // skips entirely: with NoAuto a single outage strands the UE on LTE for the rest of the run.
    bool endcSwitchBack = true;
    double outageDb = -5.0;
    // NR-to-NR handover mode. ns-3's "Threshold" hands a UE over as soon as another cell is
    // hoSinrDiff better, with no time-to-trigger: with several cells and a channel that is redrawn
    // every 100 ms this causes ping-pong. "FixedTtt"/"DynamicTtt" only hand over after the
    // advantage has held for a time-to-trigger, and they return a UE from LTE to NR after an
    // outage just like "Threshold" (LteEnbRrc::TttBasedHandover). Empty = the v1 mapping from
    // --endcSwitchBack (Threshold / NoAuto), which keeps single-cell runs byte-identical to v1.
    std::string handoverMode = "";

    // ── standards profiles (see the header comment) ──
    std::string radioProfile = ArgValue(argc, argv, "radioProfile", "v1");
    std::string traffic = "scenario";
    uint32_t mcsTable = 1;          // 1 = 64-QAM (ns-3 MmWaveEesmIrT1), 2 = 256-QAM (MmWaveEesmIrT2)
    double ueSpeedKmh = 0.0;
    double fullBufferMbps = 0.0;    // per UE; 0 = 1.3 x the carrier's peak rate / active UEs
    uint32_t kpiEmbbUes = 10;       // eMBB UEs per cell in kpi-load (M.2412 dense urban: 10 per TRxP)
    std::string direction = "dl";
    double kpiStartS = 1.0;
    double mmtcDensityPerKm2 = 1e8; // IMT-2030 upper range (IMT-2020 minimum: 1e6)
    if (radioProfile == "5g-fr1")
    {
        mcsTable = 2;
    }
    else if (radioProfile == "5g-fr2")
    {
        centerFreq = 28e9;
        bandwidth = 400e6;
        numerology = 3;
        mcsTable = 2;
        gnbTxPower = 40.0;      // 33 dBm / 80 MHz (M.2412 30 GHz micro) scaled to 400 MHz
        gnbNoiseFigure = 7.0;
        ueAntennas = 16;
        cellRadius = 100.0;
    }
    else if (radioProfile == "6g-fr3")
    {
        centerFreq = 7e9;
        bandwidth = 400e6;
        numerology = 3;
        mcsTable = 2;
        gnbTxPower = 47.0;      // same power spectral density as the v1 n78 carrier (41 dBm / 100 MHz)
        cellRadius = 100.0;
    }
    else
    {
        NS_ABORT_MSG_IF(radioProfile != "v1", "--radioProfile must be v1, 5g-fr1, 5g-fr2 or 6g-fr3");
    }

    CommandLine cmd(__FILE__);
    cmd.AddValue("policy", "shared | static | priority | orch", policy);
    cmd.AddValue("scenario", "in_contract | stress", scenario);
    cmd.AddValue("simTime", "simulation time (s)", g_simTime);
    cmd.AddValue("outDir", "output directory", outDir);
    cmd.AddValue("kpiFifo", "FIFO for KPIs to the orchestrator (policy=orch)", kpiFifo);
    cmd.AddValue("ctrlFifo", "FIFO for quotas from the orchestrator (policy=orch)", ctrlFifo);
    cmd.AddValue("centerFreq", "carrier frequency (Hz)", centerFreq);
    cmd.AddValue("bandwidth", "carrier bandwidth (Hz)", bandwidth);
    cmd.AddValue("gnbTxPower", "gNB transmit power (dBm)", gnbTxPower);
    cmd.AddValue("gnbAntennas", "gNB array elements (square)", gnbAntennas);
    cmd.AddValue("ueAntennas", "UE array elements (square)", ueAntennas);
    cmd.AddValue("cellRadius", "max UE distance from gNB (m)", cellRadius);
    cmd.AddValue("rlcAm", "RLC acknowledged mode", rlcAm);
    cmd.AddValue("urllcMcsBackoff", "MCS back-off for URLLC UEs", urllcMcsBackoff);
    cmd.AddValue("bufferKb", "RLC transmit buffer (kB)", bufferKb);
    cmd.AddValue("coreDelayMs", "delay between traffic source and gNB (ms)", coreDelayMs);
    cmd.AddValue("nUrllc", "representative URLLC-1 UEs (40 controllers spread over them)", nUrllc);
    cmd.AddValue("nEmbb1", "representative eMBB-1 UEs at flash-crowd peak (22 users spread)", nEmbb1);
    cmd.AddValue("nMiot", "representative MIoT-1 gateway UEs (5000 meters spread)", nMiot);
    cmd.AddValue("nEmbb2", "representative eMBB-2 UEs (4 users spread)", nEmbb2);
    cmd.AddValue("channelModel", "spectrum propagation loss model type", channelModel);
    cmd.AddValue("perPckToLte", "share of DL packets on the LTE leg of the EN-DC split bearer", perPckToLte);
    cmd.AddValue("endcSwitchBack",
                 "return a UE to the NR leg when its outage ends (Threshold mode); false = ns-3 NoAuto, "
                 "which never switches back",
                 endcSwitchBack);
    cmd.AddValue("outageDb", "NR SINR below which a UE is switched to the LTE leg (dB)", outageDb);
    cmd.AddValue("nCells", "number of NR cells (gNBs); 1 = the v1 single-cell layout", nCells);
    cmd.AddValue("isd", "inter-site distance between neighbouring gNBs (m), nCells > 1", isd);
    cmd.AddValue("hoSinrDiff", "SINR advantage (dB) of another NR cell that triggers a handover", hoSinrDiff);
    cmd.AddValue("numerology", "NR numerology: 2 (60 kHz, 0.25 ms slots) or 3 (120 kHz, 0.125 ms slots)",
                 numerology);
    cmd.AddValue("eventScale",
                 "compress the scenario's event times by this factor (1 = the 120 s scenario; "
                 "robustness testing only)",
                 g_eventScale);
    cmd.AddValue("handoverMode",
                 "NR-to-NR handover mode: Threshold | FixedTtt | DynamicTtt | NoAuto "
                 "(empty = from --endcSwitchBack, the v1 behaviour)",
                 handoverMode);
    cmd.AddValue("radioProfile", "v1 | 5g-fr1 | 5g-fr2 | 6g-fr3 (carrier defaults, see header)", radioProfile);
    cmd.AddValue("mcsTable", "MCS/CQI table: 1 = 64-QAM, 2 = 256-QAM", mcsTable);
    cmd.AddValue("traffic", "scenario | kpi-latency | kpi-load | kpi-peak", traffic);
    cmd.AddValue("ueSpeedKmh", "speed of the eMBB-1 UEs (random walk), 0 = static", ueSpeedKmh);
    cmd.AddValue("fullBufferMbps", "offered rate per full-buffer UE (0 = automatic)", fullBufferMbps);
    cmd.AddValue("kpiEmbbUes", "full-buffer eMBB UEs per cell in kpi-load", kpiEmbbUes);
    cmd.AddValue("direction", "full-buffer direction in kpi-load / kpi-peak: dl | ul", direction);
    cmd.AddValue("kpiStartS", "start of the KPI measurement window (s)", kpiStartS);
    cmd.AddValue("mmtcDensityPerKm2", "mMTC device density whose reports are generated in kpi-load",
                 mmtcDensityPerKm2);
    cmd.Parse(argc, argv);
    NS_ABORT_MSG_IF(mcsTable != 1 && mcsTable != 2, "--mcsTable must be 1 or 2");
    NS_ABORT_MSG_IF(traffic != "scenario" && traffic != "kpi-latency" && traffic != "kpi-load" &&
                        traffic != "kpi-peak",
                    "--traffic must be scenario, kpi-latency, kpi-load or kpi-peak");
    NS_ABORT_MSG_IF(direction != "dl" && direction != "ul", "--direction must be dl or ul");
    NS_ABORT_MSG_IF(ueSpeedKmh < 0, "--ueSpeedKmh must be >= 0");
    const bool kpiTraffic = traffic != "scenario";
    if (traffic == "kpi-load")
    {
        nEmbb1 = kpiEmbbUes;
        nEmbb2 = 1; // idle (tenant C is not part of the KPI workload)
    }
    else if (traffic == "kpi-latency" || traffic == "kpi-peak")
    {
        nEmbb1 = 1; // the probe / peak UE
        nEmbb2 = 1;
        nMiot = 1;
        if (traffic == "kpi-peak")
        {
            nUrllc = 1;
        }
    }
    NS_ABORT_MSG_IF(nCells < 1 || nCells > 7, "--nCells must be between 1 and 7");
    NS_ABORT_MSG_IF(numerology != 2 && numerology != 3, "--numerology must be 2 or 3");
    NS_ABORT_MSG_IF(nUrllc == 0 || nEmbb1 == 0 || nMiot == 0 || nEmbb2 == 0,
                    "every slice needs at least one representative UE per cell");
    NS_ABORT_MSG_IF(nCells > 1 && isd <= 0, "--isd must be positive");
    NS_ABORT_MSG_IF(g_eventScale <= 0.0 || g_eventScale > 1.0, "--eventScale must be in (0, 1]");
    kEmbb2Start *= g_eventScale;
    kEmbb2Stop *= g_eventScale;
    NS_ABORT_MSG_IF(!handoverMode.empty() && handoverMode != "Threshold" && handoverMode != "FixedTtt" &&
                        handoverMode != "DynamicTtt" && handoverMode != "NoAuto",
                    "--handoverMode must be Threshold, FixedTtt, DynamicTtt or NoAuto");
    g_wallStart = std::chrono::steady_clock::now();

    const bool stress = scenario == "stress";

    // ── slice catalogue (mirrors orchestrator/slice_profiles.py) ──
    auto& reg = SliceRegistry::Get();
    const double net = static_cast<double>(nCells); // network contract = per-cell contract x cells
    reg.slices = {
        // name, type, GBR Mbps, contract latency ms, reliability, 5QI priority, max share,
        // delay-critical, shared, static share, access floor, design latency ms
        {"URLLC-1", "URLLC", 20.0 * net, 1.0, 0.99999, 19, 0.60, true, true, 0.25, 0.0, 0.5},
        {"eMBB-1", "eMBB", 60.0 * net, 10.0, 0.999999, 68, 0.90, false, true, 0.45, 0.0, 5.0},
        {"MIoT-1", "MIoT", 3.0 * net, 300.0, 0.999999, 90, 0.30, false, true, 0.10, 0.02, 100.0},
        {"eMBB-2", "eMBB", 40.0 * net, 100.0, 0.999, 70, 0.60, false, true, 0.20, 0.0, 20.0},
    };
    reg.nCells = nCells;
    reg.Init();
    if (policy == "shared")
    {
        reg.policy = prism::Policy::SHARED;
    }
    else if (policy == "static")
    {
        reg.policy = prism::Policy::STATIC;
    }
    else if (policy == "priority")
    {
        reg.policy = prism::Policy::PRIORITY;
    }
    else if (policy == "orch")
    {
        reg.policy = prism::Policy::ORCHESTRATED;
        NS_ABORT_MSG_IF(kpiFifo.empty() || ctrlFifo.empty(), "policy=orch needs --kpiFifo and --ctrlFifo");
    }
    else
    {
        NS_FATAL_ERROR("unknown policy " << policy);
    }

    // ── radio / protocol configuration ──
    Config::SetDefault("ns3::MmWaveHelper::E2ModeNr", BooleanValue(false));
    Config::SetDefault("ns3::MmWaveHelper::E2ModeLte", BooleanValue(false));
    Config::SetDefault("ns3::MmWaveHelper::RlcAmEnabled", BooleanValue(rlcAm));
    Config::SetDefault("ns3::MmWaveHelper::HarqEnabled", BooleanValue(true));
    Config::SetDefault("ns3::MmWaveHelper::UseIdealRrc", BooleanValue(true));
    Config::SetDefault("ns3::MmWaveHelper::Scheduler", StringValue("ns3::SliceAwareMacScheduler"));
    Config::SetDefault("ns3::SliceAwareMacScheduler::HarqEnabled", BooleanValue(true));
    Config::SetDefault("ns3::SliceAwareMacScheduler::UrllcMcsBackoff", UintegerValue(urllcMcsBackoff));
    SliceRegistry::Get().urllcMcsBackoffDefault = static_cast<int>(urllcMcsBackoff);
    Config::SetDefault("ns3::MmWavePhyMacCommon::Numerology",
                       EnumValue(numerology == 3 ? MmWavePhyMacCommon::NrNumerology3
                                                 : MmWavePhyMacCommon::NrNumerology2));
    Config::SetDefault("ns3::MmWavePhyMacCommon::Bandwidth", DoubleValue(bandwidth));
    Config::SetDefault("ns3::MmWavePhyMacCommon::CenterFreq", DoubleValue(centerFreq));
    Config::SetDefault("ns3::MmWavePhyMacCommon::NumHarqProcess", UintegerValue(100));
    Config::SetDefault("ns3::MmWaveEnbPhy::TxPower", DoubleValue(gnbTxPower));
    Config::SetDefault("ns3::MmWaveEnbPhy::NoiseFigure", DoubleValue(gnbNoiseFigure));
    Config::SetDefault("ns3::MmWaveUePhy::TxPower", DoubleValue(23.0));
    Config::SetDefault("ns3::ThreeGppChannelModel::UpdatePeriod", TimeValue(MilliSeconds(100)));
    Config::SetDefault("ns3::ThreeGppChannelConditionModel::UpdatePeriod", TimeValue(MilliSeconds(100)));
    Config::SetDefault("ns3::LteRlcAm::ReportBufferStatusTimer", TimeValue(MilliSeconds(1)));
    Config::SetDefault("ns3::LteRlcUmLowLat::ReportBufferStatusTimer", TimeValue(MilliSeconds(1)));
    Config::SetDefault("ns3::LteRlcUm::MaxTxBufferSize", UintegerValue(bufferKb * 1024));
    Config::SetDefault("ns3::LteRlcUmLowLat::MaxTxBufferSize", UintegerValue(bufferKb * 1024));
    Config::SetDefault("ns3::LteRlcAm::MaxTxBufferSize", UintegerValue(bufferKb * 1024));
    // With a single NR cell, Threshold mode performs no inter-cell handovers; it only returns a
    // UE from LTE to NR once its SINR is back above outageDb + 2 dB (ns-3 hysteresis). With several
    // NR cells it also hands a UE over to a cell whose SINR is better by more than hoSinrDiff.
    Config::SetDefault("ns3::LteEnbRrc::SecondaryCellHandoverMode",
                       StringValue(!handoverMode.empty() ? handoverMode
                                                         : (endcSwitchBack ? "Threshold" : "NoAuto")));
    Config::SetDefault("ns3::LteEnbRrc::OutageThreshold", DoubleValue(outageDb));
    Config::SetDefault("ns3::LteEnbRrc::HoSinrDifference", DoubleValue(hoSinrDiff));
    Config::SetDefault("ns3::MmWavePointToPointEpcHelper::S1uLinkDelay", TimeValue(MilliSeconds(coreDelayMs)));
    Config::SetDefault("ns3::MmWavePointToPointEpcHelper::X2LinkDelay", TimeValue(Seconds(0)));
    Config::SetDefault("ns3::McEnbPdcp::perPckToLTE", DoubleValue(perPckToLte));
    {
        // the AMC (CQI -> MCS, TB sizes) and the PHY error model must use the same MCS table
        TypeId em = TypeId::LookupByName(mcsTable == 2 ? "ns3::MmWaveEesmIrT2" : "ns3::MmWaveEesmIrT1");
        Config::SetDefault("ns3::MmWaveAmc::ErrorModelType", TypeIdValue(em));
        Config::SetDefault("ns3::MmWaveSpectrumPhy::ErrorModelType", TypeIdValue(em));
    }
    // parse again so explicit --ns3::Class::Attribute=value options override the defaults above
    cmd.Parse(argc, argv);

    reg.slotS = 0.001 / (numerology == 3 ? 8.0 : 4.0); // 4 (num. 2) or 8 (num. 3) slots per 1 ms
    reg.dataSymPerSlot = 14 - 2; // 1 DL + 1 UL control symbol per slot

    Ptr<MmWaveHelper> mmwaveHelper = CreateObject<MmWaveHelper>();
    mmwaveHelper->SetPathlossModelType("ns3::ThreeGppUmiStreetCanyonPropagationLossModel");
    mmwaveHelper->SetChannelConditionModelType("ns3::ThreeGppUmiStreetCanyonChannelConditionModel");
    mmwaveHelper->SetChannelModelType(channelModel);
    uint32_t gSide = static_cast<uint32_t>(std::lround(std::sqrt(gnbAntennas)));
    uint32_t uSide = static_cast<uint32_t>(std::lround(std::sqrt(ueAntennas)));
    mmwaveHelper->SetEnbPhasedArrayModelAttribute("NumColumns", UintegerValue(gSide));
    mmwaveHelper->SetEnbPhasedArrayModelAttribute("NumRows", UintegerValue(gSide));
    mmwaveHelper->SetUePhasedArrayModelAttribute("NumColumns", UintegerValue(uSide));
    mmwaveHelper->SetUePhasedArrayModelAttribute("NumRows", UintegerValue(uSide));

    Ptr<MmWavePointToPointEpcHelper> epcHelper = CreateObject<MmWavePointToPointEpcHelper>();
    mmwaveHelper->SetEpcHelper(epcHelper);

    // ── core / remote host ──
    Ptr<Node> pgw = epcHelper->GetPgwNode();
    NodeContainer remoteHostContainer;
    remoteHostContainer.Create(1);
    Ptr<Node> remoteHost = remoteHostContainer.Get(0);
    InternetStackHelper internet;
    internet.Install(remoteHostContainer);
    PointToPointHelper p2ph;
    p2ph.SetDeviceAttribute("DataRate", DataRateValue(DataRate("100Gb/s")));
    p2ph.SetDeviceAttribute("Mtu", UintegerValue(2500));
    p2ph.SetChannelAttribute("Delay", TimeValue(Seconds(0)));
    NetDeviceContainer internetDevices = p2ph.Install(pgw, remoteHost);
    Ipv4AddressHelper ipv4h;
    ipv4h.SetBase("1.0.0.0", "255.0.0.0");
    Ipv4InterfaceContainer internetIfs = ipv4h.Assign(internetDevices);
    const Ipv4Address remoteHostAddr = internetIfs.GetAddress(1);
    Ipv4StaticRoutingHelper ipv4RoutingHelper;
    ipv4RoutingHelper.GetStaticRouting(remoteHost->GetObject<Ipv4>())
        ->AddNetworkRouteTo(Ipv4Address("7.0.0.0"), Ipv4Mask("255.0.0.0"), 1);

    // ── UE populations per slice (representative UEs, per cell) ──
    // UE index layout: slice-major, then cell, then UE (UEs of one slice have consecutive IMSIs;
    // with one cell this is exactly the v1 layout).
    struct UeGroup
    {
        std::string slice;
        uint32_t count; // per cell
    };
    std::vector<UeGroup> groups = {{"URLLC-1", nUrllc}, {"eMBB-1", nEmbb1}, {"MIoT-1", nMiot}, {"eMBB-2", nEmbb2}};
    std::vector<uint32_t> groupOffset;
    uint32_t nUes = 0;
    for (auto& g : groups)
    {
        groupOffset.push_back(nUes);
        nUes += g.count * nCells;
    }
    auto ueIndex = [&](size_t g, uint32_t c, uint32_t k) { return groupOffset[g] + c * groups[g].count + k; };

    NodeContainer ueNodes, gnbNodes, lteNodes;
    gnbNodes.Create(nCells);
    lteNodes.Create(1);
    ueNodes.Create(nUes);

    Vector center(0, 0, 10.0);
    // gNBs on a ring around the LTE anchor so that neighbouring gNBs are `isd` apart
    std::vector<Vector> gnbPos;
    const double ring = nCells > 1 ? isd / (2.0 * std::sin(M_PI / nCells)) : 0.0;
    for (uint32_t c = 0; c < nCells; ++c)
    {
        double a = M_PI / 2 + 2.0 * M_PI * c / nCells;
        gnbPos.push_back(nCells == 1 ? center
                                     : Vector(center.x + ring * std::cos(a), center.y + ring * std::sin(a), center.z));
    }
    MobilityHelper bsMob;
    Ptr<ListPositionAllocator> bsPos = CreateObject<ListPositionAllocator>();
    bsPos->Add(center); // LTE anchor
    for (auto& p : gnbPos)
    {
        bsPos->Add(p);
    }
    bsMob.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    bsMob.SetPositionAllocator(bsPos);
    bsMob.Install(lteNodes);
    bsMob.Install(gnbNodes);

    Ptr<UniformRandomVariable> posRv = CreateObject<UniformRandomVariable>();
    posRv->SetStream(1000);
    std::vector<Vector> uePosList(nUes);
    std::vector<uint32_t> ueHome(nUes, 0);
    for (size_t g = 0; g < groups.size(); ++g)
    {
        for (uint32_t c = 0; c < nCells; ++c)
        {
            for (uint32_t k = 0; k < groups[g].count; ++k)
            {
                ueHome[ueIndex(g, c, k)] = c;
                Vector p = RandomInDisc(posRv, gnbPos[c], 15.0, cellRadius, 1.5);
                if (traffic == "kpi-peak" && g == 1)
                {
                    p = Vector(gnbPos[c].x + 20.0, gnbPos[c].y, 1.5); // peak-rate UE close to its gNB
                }
                uePosList[ueIndex(g, c, k)] = p;
            }
        }
    }
    // eMBB-1 UEs move with --ueSpeedKmh (random walk inside the network area); all others are static
    double xMin = 1e9, xMax = -1e9, yMin = 1e9, yMax = -1e9;
    for (auto& p : gnbPos)
    {
        xMin = std::min(xMin, p.x - cellRadius);
        xMax = std::max(xMax, p.x + cellRadius);
        yMin = std::min(yMin, p.y - cellRadius);
        yMax = std::max(yMax, p.y + cellRadius);
    }
    // Static UEs are installed through MobilityHelper exactly as before: its constructor creates a
    // random position allocator, which takes random-stream numbers; dropping it would shift every
    // later stream (channel included) and change all default runs.
    Ptr<ListPositionAllocator> uePos = CreateObject<ListPositionAllocator>();
    NodeContainer staticUes;
    for (uint32_t u = 0; u < nUes; ++u)
    {
        bool moving = ueSpeedKmh > 0 && u >= groupOffset[1] && u < groupOffset[1] + nEmbb1 * nCells;
        if (moving)
        {
            Ptr<RandomWalk2dMobilityModel> m = CreateObject<RandomWalk2dMobilityModel>();
            std::ostringstream speed;
            speed << "ns3::ConstantRandomVariable[Constant=" << ueSpeedKmh / 3.6 << "]";
            m->SetAttribute("Mode", StringValue("Time"));
            m->SetAttribute("Time", TimeValue(Seconds(1.0)));
            m->SetAttribute("Speed", StringValue(speed.str()));
            m->SetAttribute("Bounds", RectangleValue(Rectangle(xMin, xMax, yMin, yMax)));
            Vector p = uePosList[u];
            p.x = std::min(std::max(p.x, xMin), xMax);
            p.y = std::min(std::max(p.y, yMin), yMax);
            m->SetPosition(p);
            m->AssignStreams(7000 + u);
            ueNodes.Get(u)->AggregateObject(m);
        }
        else
        {
            uePos->Add(uePosList[u]);
            staticUes.Add(ueNodes.Get(u));
        }
    }
    MobilityHelper ueMob;
    ueMob.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    ueMob.SetPositionAllocator(uePos);
    ueMob.Install(staticUes);

    NetDeviceContainer lteDevs = mmwaveHelper->InstallLteEnbDevice(lteNodes);
    NetDeviceContainer gnbDevs = mmwaveHelper->InstallEnbDevice(gnbNodes);
    NetDeviceContainer ueDevs = mmwaveHelper->InstallMcUeDevice(ueNodes);

    // aborts (fatal error) if the path matches nothing, so outage counts can never silently be 0
    g_outageDb = outageDb;
    Config::ConnectWithoutContext("/NodeList/*/DeviceList/*/$ns3::LteEnbNetDevice/LteEnbRrc/NotifyMmWaveSinr",
                                  MakeCallback(&OnMmWaveSinr));

    internet.Install(ueNodes);
    Ipv4InterfaceContainer ueIp = epcHelper->AssignUeIpv4Address(ueDevs);
    for (uint32_t u = 0; u < nUes; ++u)
    {
        ipv4RoutingHelper.GetStaticRouting(ueNodes.Get(u)->GetObject<Ipv4>())
            ->SetDefaultRoute(epcHelper->GetUeDefaultGatewayAddress(), 1);
    }
    mmwaveHelper->AddX2Interface(lteNodes, gnbNodes);
    mmwaveHelper->AttachToClosestEnb(ueDevs, gnbDevs, lteDevs);

    // slice membership: IMSI -> slice; scheduler RNTI lookup through the gNB RRC
    std::vector<int> ueSlice(nUes);
    std::vector<uint64_t> ueImsi(nUes);
    for (size_t g = 0; g < groups.size(); ++g)
    {
        for (uint32_t c = 0; c < nCells; ++c)
        {
            for (uint32_t k = 0; k < groups[g].count; ++k)
            {
                uint32_t u = ueIndex(g, c, k);
                ueSlice[u] = reg.SliceIndex(groups[g].slice);
                ueImsi[u] = DynamicCast<McUeNetDevice>(ueDevs.Get(u))->GetImsi();
                reg.imsiToSlice[ueImsi[u]] = ueSlice[u];
            }
        }
    }
    // Pair every slice-aware scheduler with its cell through the MAC it serves (not creation
    // order): a wrong pairing would silently map UEs to the wrong slices.
    auto& scheds = SliceAwareMacScheduler::Instances();
    NS_ABORT_MSG_IF(scheds.size() != gnbDevs.GetN(), "expected one slice-aware scheduler per gNB");
    std::map<uint16_t, uint32_t> cellIndexOfId;
    for (uint32_t i = 0; i < gnbDevs.GetN(); ++i)
    {
        Ptr<MmWaveEnbNetDevice> dev = DynamicCast<MmWaveEnbNetDevice>(gnbDevs.Get(i));
        MmWaveMacSchedSapUser* sap = dev->GetMac()->GetMmWaveMacSchedSapUser();
        SliceAwareMacScheduler* match = nullptr;
        for (auto* sc : scheds)
        {
            if (sc->GetMacSchedSapUser() == sap)
            {
                NS_ABORT_MSG_IF(match != nullptr, "two schedulers serve the MAC of gNB " << i);
                match = sc;
            }
        }
        NS_ABORT_MSG_IF(match == nullptr, "no slice-aware scheduler serves the MAC of gNB " << i);
        match->SetRrc(dev->GetRrc());
        match->SetCellIndex(i);
        cellIndexOfId[dev->GetCellId()] = i;
    }
    // initial serving cell of every UE (the closest gNB it attached to); schedulers update it after
    // handovers
    for (uint32_t u = 0; u < nUes; ++u)
    {
        Ptr<MmWaveEnbNetDevice> target = DynamicCast<McUeNetDevice>(ueDevs.Get(u))->GetMmWaveTargetEnb();
        uint32_t cell = ueHome[u];
        if (target && cellIndexOfId.count(target->GetCellId()))
        {
            cell = cellIndexOfId[target->GetCellId()];
        }
        reg.SetUeCell(ueImsi[u], cell);
    }

    // ── traffic ──
    const uint16_t port = 9000;
    int64_t stream = 5000;
    for (uint32_t u = 0; u < nUes; ++u)
    {
        Ptr<prism::SliceSinkApp> sink = CreateObject<prism::SliceSinkApp>();
        sink->SetPort(port);
        ueNodes.Get(u)->AddApplication(sink);
        sink->SetStartTime(Seconds(0));
    }
    const double trafficStart = 0.5; // after attachment
    const uint32_t kMaxPayloadBytes = 1400;
    auto addApp = [&](uint32_t u, SliceTrafficApp::Mode mode, uint32_t bytes, double param, double start, double stop) {
        Ptr<SliceTrafficApp> app = CreateObject<SliceTrafficApp>();
        app->Configure(InetSocketAddress(ueIp.GetAddress(u), port), ueSlice[u], mode, bytes, param);
        app->SetImsi(ueImsi[u]);
        stream += app->AssignStreams(stream);
        remoteHost->AddApplication(app);
        app->SetStartTime(Seconds(std::max(start, trafficStart)));
        app->SetStopTime(Seconds(std::min(stop, g_simTime)));
    };

    // uplink traffic (KPI profiles only): UE -> edge server, received by a sink on the remote host
    if (kpiTraffic)
    {
        Ptr<prism::SliceSinkApp> sink = CreateObject<prism::SliceSinkApp>();
        sink->SetPort(port);
        remoteHost->AddApplication(sink);
        sink->SetStartTime(Seconds(0));
    }
    auto addUlApp = [&](uint32_t u, SliceTrafficApp::Mode mode, uint32_t bytes, double param, double start,
                        double stop) {
        Ptr<SliceTrafficApp> app = CreateObject<SliceTrafficApp>();
        app->Configure(InetSocketAddress(remoteHostAddr, port), ueSlice[u], mode, bytes, param);
        app->SetImsi(ueImsi[u]);
        app->SetUplink(true);
        stream += app->AssignStreams(stream);
        ueNodes.Get(u)->AddApplication(app);
        app->SetStartTime(Seconds(std::max(start, trafficStart)));
        app->SetStopTime(Seconds(std::min(stop, g_simTime)));
    };
    // full-buffer rate per UE: 1.3 x the carrier's peak rate over the UEs sharing it, so every UE
    // stays backlogged (peak spectral efficiency ~6.4 bit/s/Hz with 256-QAM, ~4.8 with 64-QAM, after
    // the 2 control symbols per slot)
    const double carrierPeakMbps = bandwidth / 1e6 * (mcsTable == 2 ? 6.4 : 4.8);
    auto fbRate = [&](uint32_t uesSharing) {
        return fullBufferMbps > 0 ? fullBufferMbps : 1.3 * carrierPeakMbps / std::max<uint32_t>(1, uesSharing);
    };
    auto addFullBuffer = [&](uint32_t u, double mbps) {
        if (direction == "ul")
        {
            addUlApp(u, SliceTrafficApp::CBR, kMaxPayloadBytes, mbps, 0, g_simTime);
        }
        else
        {
            addApp(u, SliceTrafficApp::CBR, kMaxPayloadBytes, mbps, 0, g_simTime);
        }
    };
    // mMTC reports for the connection-density KPI (M.2412 traffic model: one 32 B message per device
    // every 2 h, Poisson). The area is the hexagonal cell of the layout (ISD), or the disc of radius
    // cellRadius with one cell. Devices are aggregated on the gateway UEs: the traffic volume is the
    // one of that device density, the per-device random access is not simulated (ideal RRC).
    const double cellAreaKm2 = (nCells > 1 ? std::sqrt(3.0) / 2.0 * isd * isd : M_PI * cellRadius * cellRadius) / 1e6;
    const double mmtcReportsPerS = mmtcDensityPerKm2 * cellAreaKm2 / 7200.0;

    for (uint32_t c = 0; kpiTraffic && c < nCells; ++c)
    {
        if (traffic == "kpi-latency")
        {
            // URLLC: the 40 controllers (32 B every 2 ms) DL, plus one 32 B UL report every 1 ms per UE
            for (uint32_t d = 0; d < 40; ++d)
            {
                addApp(ueIndex(0, c, d % nUrllc), SliceTrafficApp::PERIODIC, 32, 0.002, 0, g_simTime);
            }
            for (uint32_t k = 0; k < nUrllc; ++k)
            {
                addUlApp(ueIndex(0, c, k), SliceTrafficApp::PERIODIC, 32, 0.001, 0, g_simTime);
            }
            // eMBB user-plane latency probe: small packets every 1 ms, both directions
            addApp(ueIndex(1, c, 0), SliceTrafficApp::PERIODIC, 32, 0.001, 0, g_simTime);
            addUlApp(ueIndex(1, c, 0), SliceTrafficApp::PERIODIC, 32, 0.001, 0, g_simTime);
        }
        else if (traffic == "kpi-load")
        {
            for (uint32_t k = 0; k < nEmbb1; ++k)
            {
                addFullBuffer(ueIndex(1, c, k), fbRate(nEmbb1));
            }
            for (uint32_t d = 0; d < 40; ++d)
            {
                addApp(ueIndex(0, c, d % nUrllc), SliceTrafficApp::PERIODIC, 32, 0.002, 0, g_simTime);
            }
            for (uint32_t k = 0; k < nUrllc; ++k)
            {
                addUlApp(ueIndex(0, c, k), SliceTrafficApp::PERIODIC, 32, 0.001, 0, g_simTime);
            }
            for (uint32_t k = 0; k < nMiot; ++k)
            {
                addUlApp(ueIndex(2, c, k), SliceTrafficApp::POISSON, 32, mmtcReportsPerS / nMiot, 0, g_simTime);
            }
        }
        else // kpi-peak
        {
            addFullBuffer(ueIndex(1, c, 0), fbRate(1));
        }
    }

    // All scenario traffic is downlink (edge server -> UE). Every cell carries the full v1 traffic mix
    // on its own UEs (cell c's copy of each slice uses that cell's UEs of the slice).
    for (uint32_t c = 0; !kpiTraffic && c < nCells; ++c)
    {
        // URLLC-1: 40 controllers (32 B every 2 ms) on nUrllc UEs; alarm burst 90-92 s: 50 devices
        // at 1 ms (stress: 150 devices -> breaches the contract)
        for (uint32_t d = 0; d < 40; ++d)
        {
            addApp(ueIndex(0, c, d % nUrllc), SliceTrafficApp::PERIODIC, 32, 0.002, 0, g_simTime);
        }
        for (uint32_t d = 0; d < (stress ? 150u : 50u); ++d)
        {
            addApp(ueIndex(0, c, d % nUrllc), SliceTrafficApp::PERIODIC, 32, 0.001,
                   90.0 * g_eventScale, 92.0 * g_eventScale);
        }
        // eMBB-1: 6 users at 12 Mbps video; flash crowd ramps to 22 users 40-55 s, holds, back to 6
        // by 80 s. User j is carried by UE j % nEmbb1 and joins/leaves at the same times as in the
        // test bench.
        for (uint32_t j = 0; j < 22; ++j)
        {
            double on = j < 6 ? 0.0 : (40.0 + (j - 6) * 15.0 / 16.0) * g_eventScale;
            double off = j < 6 ? g_simTime : (70.0 + (22.0 - j) * 10.0 / 16.0) * g_eventScale;
            addApp(ueIndex(1, c, j % nEmbb1), SliceTrafficApp::VIDEO, 0, 12.0, on, off);
        }
        // MIoT-1: 5000 meters, 100 B, one report per 5 s each (Poisson), aggregated on nMiot
        // gateways; reconnection storm 60-63 s (stress: 400 B reports -> breaches the contract)
        for (uint32_t k = 0; k < nMiot; ++k)
        {
            addApp(ueIndex(2, c, k), SliceTrafficApp::POISSON, 100, 5000.0 / 5.0 / nMiot, 0, g_simTime);
            addApp(ueIndex(2, c, k), SliceTrafficApp::POISSON, stress ? 400 : 100, 5000.0 / 3.0 / nMiot,
                   60.0 * g_eventScale, 63.0 * g_eventScale);
        }
        // eMBB-2 (tenant C): 4 users at 8 Mbps live video, 30-100 s
        for (uint32_t j = 0; j < 4; ++j)
        {
            addApp(ueIndex(3, c, j % nEmbb2), SliceTrafficApp::VIDEO, 0, 8.0, kEmbb2Start, kEmbb2Stop);
        }
    }

    if (kpiTraffic)
    {
        reg.kpiEnabled = true;
        reg.kpiStartS = kpiStartS;
        reg.kpiEndS = g_simTime - 0.1; // packets generated later may still be in flight at the end
        NS_ABORT_MSG_IF(reg.kpiEndS <= kpiStartS, "--simTime must exceed --kpiStartS + 0.1 s");
    }

    // ── control loop ──
    if (reg.policy == prism::Policy::ORCHESTRATED)
    {
        g_bridge.enabled = true;
        g_bridge.kpiOut.open(kpiFifo);
        g_bridge.ctrlIn.open(ctrlFifo);
        NS_ABORT_MSG_IF(!g_bridge.kpiOut.is_open() || !g_bridge.ctrlIn.is_open(), "cannot open FIFOs");
    }
    Simulator::Schedule(Seconds(0), &InitialControl);
    Simulator::Schedule(Seconds(SliceRegistry::kWindowS), &ControlTick);

    std::cerr << "PRISM slice scenario: policy=" << policy << " scenario=" << scenario
              << " UEs=" << nUes << " carrier=" << centerFreq / 1e9 << " GHz/" << bandwidth / 1e6
              << " MHz simTime=" << g_simTime << " cells=" << nCells << " numerology=" << numerology
              << std::endl;

    Simulator::Stop(Seconds(g_simTime + 1e-6));
    Simulator::Run();

    std::ofstream w(outDir + "/windows.jsonl");
    w << reg.EvaluationJsonLines();
    if (nCells > 1)
    {
        std::ofstream cl(outDir + "/cells.jsonl");
        cl << reg.CellsJsonLines();
    }
    {
        // video frame delay and frame jitter (new file; the other outputs are unchanged)
        std::ofstream fr(outDir + "/frames.jsonl");
        fr << reg.FramesJsonLines();
    }
    if (kpiTraffic)
    {
        std::ofstream kpi(outDir + "/kpi.json");
        kpi << reg.KpiJson() << "\n";
    }
    std::ofstream tot(outDir + "/totals.json");
    tot << reg.TotalsJson(std::max(1.0, g_simTime - SliceRegistry::kFinalizeS));
    std::ofstream meta(outDir + "/meta.json");
    meta << "{\"policy\":\"" << policy << "\",\"scenario\":\"" << scenario << "\",\"simTime\":" << g_simTime
         << ",\"rngRun\":" << RngSeedManager::GetRun() << ",\"centerFreqHz\":" << centerFreq
         << ",\"bandwidthHz\":" << bandwidth << ",\"numerology\":" << numerology
         << ",\"gnbTxPowerDbm\":" << gnbTxPower
         << ",\"gnbAntennas\":" << gnbAntennas << ",\"ueAntennas\":" << ueAntennas
         << ",\"cellRadiusM\":" << cellRadius << ",\"rlcAm\":" << (rlcAm ? "true" : "false")
         << ",\"urllcMcsBackoff\":" << urllcMcsBackoff << ",\"ues\":" << nUes
         << ",\"perPckToLte\":" << perPckToLte << ",\"coreDelayMs\":" << coreDelayMs
         << ",\"bufferKb\":" << bufferKb
         << ",\"endcSwitchBack\":" << (endcSwitchBack ? "true" : "false") << ",\"outageDb\":" << outageDb
         << ",\"dataSymPerSlot\":" << reg.dataSymPerSlot << ",\"slotS\":" << reg.slotS;
    if (radioProfile != "v1" || kpiTraffic || mcsTable != 1)
    {
        // standards-evaluation runs (v1/v2 campaign meta.json is unchanged)
        meta << ",\"radioProfile\":\"" << radioProfile << "\",\"mcsTable\":" << mcsTable << ",\"traffic\":\""
             << traffic << "\",\"direction\":\"" << direction << "\",\"ueSpeedKmh\":" << ueSpeedKmh
             << ",\"gnbNoiseFigureDb\":" << gnbNoiseFigure << ",\"carrierPeakMbpsNominal\":" << carrierPeakMbps
             << ",\"fullBufferMbpsPerUe\":"
             << (traffic == "kpi-load" ? fbRate(nEmbb1) : traffic == "kpi-peak" ? fbRate(1) : 0.0)
             << ",\"kpiEmbbUesPerCell\":" << (traffic == "kpi-load" ? nEmbb1 : 0)
             << ",\"mmtcDensityPerKm2\":" << (traffic == "kpi-load" ? mmtcDensityPerKm2 : 0.0)
             << ",\"cellAreaKm2\":" << cellAreaKm2;
    }
    if (g_eventScale != 1.0)
    {
        meta << ",\"eventScale\":" << g_eventScale; // compressed timeline: robustness test only
    }
    if (nCells > 1)
    {
        // v2 multi-cell summary (single-cell meta.json stays byte-compatible with v1)
        meta << ",\"nCells\":" << nCells << ",\"isdM\":" << isd << ",\"hoSinrDiffDb\":" << hoSinrDiff
             << ",\"handoverMode\":\""
             << (!handoverMode.empty() ? handoverMode : (endcSwitchBack ? "Threshold" : "NoAuto")) << "\""
             << ",\"uesPerCellPerSlice\":{\"URLLC-1\":" << nUrllc << ",\"eMBB-1\":" << nEmbb1
             << ",\"MIoT-1\":" << nMiot << ",\"eMBB-2\":" << nEmbb2 << "}"
             << ",\"servingCellChanges\":" << reg.CellChanges();
        uint64_t stale = 0;
        for (auto* sc : SliceAwareMacScheduler::Instances())
        {
            stale += sc->GetStaleHarqFeedback();
        }
        meta << ",\"staleHarqFeedbackDropped\":" << stale << ",\"uesServedAtEnd\":[";
        for (uint32_t c = 0; c < nCells; ++c)
        {
            meta << (c ? "," : "") << "{";
            for (size_t sl = 0; sl < reg.slices.size(); ++sl)
            {
                meta << (sl ? "," : "") << "\"" << reg.slices[sl].name
                     << "\":" << reg.UesInCell(c, static_cast<int>(sl));
            }
            meta << "}";
        }
        meta << "],\"gnbPositions\":[";
        for (uint32_t c = 0; c < nCells; ++c)
        {
            meta << (c ? "," : "") << "[" << gnbPos[c].x << "," << gnbPos[c].y << "]";
        }
        meta << "]";
    }
    {
        // per-slice NR outage summary: episodes, share of SINR reports in outage, UEs still in
        // outage at the end of the run
        std::map<std::string, OutageStats> bySlice;
        std::map<std::string, int> stuck;
        for (auto& kv : g_outage)
        {
            int s = reg.SliceOfImsi(kv.first);
            std::string name = s >= 0 ? reg.slices[s].name : "unclassified";
            auto& agg = bySlice[name];
            agg.reports += kv.second.reports;
            agg.outageReports += kv.second.outageReports;
            agg.entries += kv.second.entries;
            stuck[name] += kv.second.inOutage ? 1 : 0;
        }
        meta << ",\"nrOutage\":{";
        bool first = true;
        for (auto& kv : bySlice)
        {
            meta << (first ? "" : ",") << "\"" << kv.first << "\":{\"episodes\":" << kv.second.entries
                 << ",\"reportShare\":"
                 << (kv.second.reports ? double(kv.second.outageReports) / kv.second.reports : 0.0)
                 << ",\"reports\":" << kv.second.reports << ",\"uesInOutageAtEnd\":" << stuck[kv.first]
                 << "}";
            first = false;
        }
        meta << "}";
        // contract policer used for delay-critical priority: share of slots out of contract
        meta << ",\"contractPolicer\":{";
        bool firstP = true;
        for (size_t s = 0; s < reg.slices.size(); ++s)
        {
            if (!reg.slices[s].delayCritical)
            {
                continue;
            }
            uint64_t c = reg.ContractChecks(static_cast<int>(s));
            uint64_t b = reg.ContractBreaches(static_cast<int>(s));
            meta << (firstP ? "" : ",") << "\"" << reg.slices[s].name << "\":{\"slotsChecked\":" << c
                 << ",\"slotsOutOfContract\":" << b << "}";
            firstP = false;
        }
        meta << "}";
    }
    meta << "}\n";
    if (g_bridge.enabled)
    {
        g_bridge.kpiOut << "{\"done\":true}" << std::endl;
    }
    Simulator::Destroy();
    return 0;
}
