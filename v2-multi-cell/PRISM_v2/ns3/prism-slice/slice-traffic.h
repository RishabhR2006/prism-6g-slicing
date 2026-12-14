/* PRISM per-slice traffic: UDP downlink generators (periodic / Poisson / video frames)
 * and a sink that reports per-packet delivery to the slice registry. */
#ifndef PRISM_SLICE_TRAFFIC_H
#define PRISM_SLICE_TRAFFIC_H

#include <ns3/address.h>
#include <ns3/application.h>
#include <ns3/event-id.h>
#include <ns3/random-variable-stream.h>
#include <ns3/socket.h>

namespace ns3
{
namespace prism
{

class SliceTrafficApp : public Application
{
  public:
    enum Mode
    {
        PERIODIC, // one packet every `interval` seconds, random initial phase
        POISSON,  // exponential inter-arrivals, `rate` packets/s
        VIDEO,    // `fps` frames/s, lognormal frame size with mean `mbps`, fragmented
        CBR       // constant bit rate `mbps` in packets of `pktBytes` (full-buffer KPI tests)
    };

    static TypeId GetTypeId();
    SliceTrafficApp();

    void Configure(Address remote, int slice, Mode mode, uint32_t pktBytes, double param, double fps = 30);
    int64_t AssignStreams(int64_t stream);
    /* IMSI of the destination UE, used to attribute demand to its serving cell (v2) */
    void SetImsi(uint64_t imsi) { m_imsi = imsi; }
    /* traffic from the UE to the edge server (KPI profiles); accounted per direction in kpi.json */
    void SetUplink(bool ul) { m_uplink = ul; }

  private:
    void StartApplication() override;
    void StopApplication() override;
    void Generate();
    void SendOne(uint32_t bytes, uint64_t frame = 0);

    Address m_remote;
    int m_slice = 0;
    uint64_t m_imsi = 0;
    bool m_uplink = false;
    Mode m_mode = PERIODIC;
    uint32_t m_pktBytes = 32;
    double m_param = 0.002;
    double m_fps = 30;
    Ptr<Socket> m_socket;
    EventId m_event;
    Ptr<UniformRandomVariable> m_uni;
    Ptr<ExponentialRandomVariable> m_exp;
    Ptr<NormalRandomVariable> m_norm;
};

class SliceSinkApp : public Application
{
  public:
    static TypeId GetTypeId();
    void SetPort(uint16_t port) { m_port = port; }

  private:
    void StartApplication() override;
    void StopApplication() override;
    void HandleRead(Ptr<Socket> socket);

    uint16_t m_port = 9000;
    Ptr<Socket> m_socket;
};

} // namespace prism
} // namespace ns3

#endif
