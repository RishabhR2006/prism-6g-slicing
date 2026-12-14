#include "slice-traffic.h"

#include "slice-registry.h"

#include <ns3/inet-socket-address.h>
#include <ns3/log.h>
#include <ns3/packet.h>
#include <ns3/simulator.h>
#include <ns3/udp-socket-factory.h>

#include <algorithm>
#include <cmath>
#include <cstring>

namespace ns3
{
namespace prism
{

NS_LOG_COMPONENT_DEFINE("PrismSliceTraffic");
NS_OBJECT_ENSURE_REGISTERED(SliceTrafficApp);
NS_OBJECT_ENSURE_REGISTERED(SliceSinkApp);

static constexpr uint32_t kMaxPayload = 1400;
static constexpr double kVideoSigma = 0.35;

TypeId
SliceTrafficApp::GetTypeId()
{
    static TypeId tid = TypeId("ns3::prism::SliceTrafficApp")
                            .SetParent<Application>()
                            .AddConstructor<SliceTrafficApp>();
    return tid;
}

SliceTrafficApp::SliceTrafficApp()
{
    m_uni = CreateObject<UniformRandomVariable>();
    m_exp = CreateObject<ExponentialRandomVariable>();
    m_norm = CreateObject<NormalRandomVariable>();
}

void
SliceTrafficApp::Configure(Address remote, int slice, Mode mode, uint32_t pktBytes, double param, double fps)
{
    m_remote = remote;
    m_slice = slice;
    m_mode = mode;
    m_pktBytes = std::max<uint32_t>(pktBytes, 8);
    m_param = param;
    m_fps = fps;
}

int64_t
SliceTrafficApp::AssignStreams(int64_t stream)
{
    m_uni->SetStream(stream);
    m_exp->SetStream(stream + 1);
    m_norm->SetStream(stream + 2);
    return 3;
}

void
SliceTrafficApp::StartApplication()
{
    m_socket = Socket::CreateSocket(GetNode(), UdpSocketFactory::GetTypeId());
    m_socket->Bind();
    m_socket->Connect(m_remote);
    double first;
    switch (m_mode)
    {
    case PERIODIC:
        first = m_uni->GetValue(0.0, m_param);
        break;
    case POISSON:
        first = m_exp->GetValue(1.0 / m_param, 0);
        break;
    case CBR:
        first = m_uni->GetValue(0.0, m_pktBytes * 8.0 / (m_param * 1e6));
        break;
    default:
        first = m_uni->GetValue(0.0, 1.0 / m_fps);
    }
    m_event = Simulator::Schedule(Seconds(first), &SliceTrafficApp::Generate, this);
}

void
SliceTrafficApp::StopApplication()
{
    Simulator::Cancel(m_event);
    if (m_socket)
    {
        m_socket->Close();
    }
}

void
SliceTrafficApp::SendOne(uint32_t bytes, uint64_t frame)
{
    auto& reg = SliceRegistry::Get();
    uint64_t id = reg.NextPacketId();
    std::vector<uint8_t> buf(bytes, 0);
    std::memcpy(buf.data(), &id, sizeof(id));
    Ptr<Packet> p = Create<Packet>(buf.data(), bytes);
    reg.OnTx(id, m_slice, bytes, m_imsi, m_uplink, frame);
    m_socket->Send(p);
}

void
SliceTrafficApp::Generate()
{
    auto& reg = SliceRegistry::Get();
    bool on = reg.active[m_slice];
    double next;
    switch (m_mode)
    {
    case PERIODIC:
        if (on)
        {
            SendOne(m_pktBytes);
        }
        next = m_param;
        break;
    case POISSON:
        if (on)
        {
            SendOne(m_pktBytes);
        }
        next = m_exp->GetValue(1.0 / m_param, 0);
        break;
    case CBR:
        if (on)
        {
            SendOne(m_pktBytes);
        }
        next = m_pktBytes * 8.0 / (m_param * 1e6);
        break;
    default: {
        // lognormal frame size with mean m_param Mbps / fps
        double meanBytes = m_param * 1e6 / 8.0 / m_fps;
        double z = m_norm->GetValue(0.0, 1.0);
        double frame = meanBytes * std::exp(kVideoSigma * z - kVideoSigma * kVideoSigma / 2.0);
        if (on)
        {
            uint32_t remaining = static_cast<uint32_t>(std::max(frame, 32.0));
            uint64_t frameId = reg.BeginFrame(m_slice, (remaining + kMaxPayload - 1) / kMaxPayload);
            while (remaining > 0)
            {
                uint32_t sz = std::min(remaining, kMaxPayload);
                SendOne(std::max<uint32_t>(sz, 32), frameId);
                remaining -= sz;
            }
        }
        next = 1.0 / m_fps;
    }
    }
    m_event = Simulator::Schedule(Seconds(next), &SliceTrafficApp::Generate, this);
}

TypeId
SliceSinkApp::GetTypeId()
{
    static TypeId tid =
        TypeId("ns3::prism::SliceSinkApp").SetParent<Application>().AddConstructor<SliceSinkApp>();
    return tid;
}

void
SliceSinkApp::StartApplication()
{
    m_socket = Socket::CreateSocket(GetNode(), UdpSocketFactory::GetTypeId());
    m_socket->Bind(InetSocketAddress(Ipv4Address::GetAny(), m_port));
    m_socket->SetRecvCallback(MakeCallback(&SliceSinkApp::HandleRead, this));
}

void
SliceSinkApp::StopApplication()
{
    if (m_socket)
    {
        m_socket->SetRecvCallback(MakeNullCallback<void, Ptr<Socket>>());
        m_socket->Close();
    }
}

void
SliceSinkApp::HandleRead(Ptr<Socket> socket)
{
    Ptr<Packet> p;
    while ((p = socket->Recv()))
    {
        if (p->GetSize() >= 8)
        {
            uint64_t id = 0;
            p->CopyData(reinterpret_cast<uint8_t*>(&id), sizeof(id));
            SliceRegistry::Get().OnRx(id);
        }
    }
}

} // namespace prism
} // namespace ns3
