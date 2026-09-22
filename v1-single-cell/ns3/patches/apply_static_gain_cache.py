"""
Performance patch for ns-3.38 ThreeGppSpectrumPropagationLossModel (used by ns-3-mmwave-oran).

For links whose two ends are not moving and have no scatterer Doppler (alpha*D == 0 for every
cluster), the per-sub-band beamforming gain |sum_c longTerm_c * exp(-j 2 pi f tau_c)|^2 does not
depend on time. It is cached per link and reused until the channel realization, the channel
parameters, the beamforming vectors (via the long-term component) or the spectrum model change.
Results are numerically identical; moving links use the original code path.

Usage (WSL):  python3 apply_static_gain_cache.py /home/oran/ns-3-mmwave-oran
Backups of the original files are written next to this script's backup dir before patching.
"""
import os
import shutil
import sys
import time

ROOT = sys.argv[1] if len(sys.argv) > 1 else "/home/oran/ns-3-mmwave-oran"
H = os.path.join(ROOT, "src/spectrum/model/three-gpp-spectrum-propagation-loss-model.h")
CC = os.path.join(ROOT, "src/spectrum/model/three-gpp-spectrum-propagation-loss-model.cc")
MARK = "PRISM static-link gain cache"

H_OLD = """    mutable std::unordered_map<uint64_t, Ptr<const LongTerm>>
        m_longTermMap;                           //!< map containing the long term components"""
H_NEW = """    mutable std::unordered_map<uint64_t, Ptr<const LongTerm>>
        m_longTermMap;                           //!< map containing the long term components

    // PRISM static-link gain cache: per-sub-band gain for links with no Doppler
    struct StaticGain
    {
        Ptr<const MatrixBasedChannelModel::ChannelMatrix> m_channel;
        Ptr<const MatrixBasedChannelModel::ChannelParams> m_params;
        Ptr<const SpectrumModel> m_model;
        PhasedArrayModel::ComplexVector m_longTerm;
        std::vector<double> m_gain;
    };

    mutable std::unordered_map<uint64_t, StaticGain> m_staticGainMap;"""

CC_OLD = """    // apply the beamforming gain
    rxPsd = CalcBeamformingGain(rxPsd,
                                longTerm,
                                channelMatrix,
                                channelParams,
                                a->GetVelocity(),
                                b->GetVelocity());

    return rxPsd;"""
CC_NEW = """    // PRISM static-link gain cache: with no motion and no scatterer Doppler the gain per
    // sub-band is time-invariant, so it is computed once per channel/beam realization.
    const Vector va = a->GetVelocity();
    const Vector vb = b->GetVelocity();
    bool staticLink = va.x == 0 && va.y == 0 && va.z == 0 && vb.x == 0 && vb.y == 0 && vb.z == 0;
    uint16_t numCluster = channelMatrix->m_channel.GetNumPages();
    for (uint16_t c = 0; staticLink && c < numCluster; c++)
    {
        staticLink = channelParams->m_alpha[c] * channelParams->m_D[c] == 0.0;
    }
    if (staticLink)
    {
        uint64_t key =
            MatrixBasedChannelModel::GetKey(aPhasedArrayModel->GetId(), bPhasedArrayModel->GetId());
        Ptr<const SpectrumModel> model = rxPsd->GetSpectrumModel();
        StaticGain& entry = m_staticGainMap[key];
        bool valid = entry.m_channel == channelMatrix && entry.m_params == channelParams &&
                     entry.m_model == model && entry.m_longTerm.GetSize() == longTerm.GetSize() &&
                     !(entry.m_longTerm != longTerm);
        if (!valid)
        {
            entry.m_channel = channelMatrix;
            entry.m_params = channelParams;
            entry.m_model = model;
            entry.m_longTerm = longTerm;
            entry.m_gain.assign(rxPsd->GetValuesN(), 0.0);
            auto sbit = rxPsd->ConstBandsBegin();
            for (size_t i = 0; i < entry.m_gain.size(); ++i, ++sbit)
            {
                std::complex<double> subsbandGain(0.0, 0.0);
                double fsb = (*sbit).fc;
                for (uint16_t cIndex = 0; cIndex < numCluster; cIndex++)
                {
                    double delay = -2 * M_PI * fsb * (channelParams->m_delay[cIndex]);
                    subsbandGain = subsbandGain +
                                   longTerm[cIndex] * std::complex<double>(cos(delay), sin(delay));
                }
                entry.m_gain[i] = norm(subsbandGain);
            }
        }
        size_t i = 0;
        for (auto vit = rxPsd->ValuesBegin(); vit != rxPsd->ValuesEnd(); ++vit, ++i)
        {
            if ((*vit) != 0.00)
            {
                *vit = (*vit) * entry.m_gain[i];
            }
        }
        return rxPsd;
    }

    // apply the beamforming gain
    rxPsd = CalcBeamformingGain(rxPsd,
                                longTerm,
                                channelMatrix,
                                channelParams,
                                a->GetVelocity(),
                                b->GetVelocity());

    return rxPsd;"""


def patch(path, old, new):
    with open(path) as f:
        src = f.read()
    if MARK in src:
        print(f"already patched: {path}")
        return
    if src.count(old) != 1:
        sys.exit(f"ERROR: expected code not found exactly once in {path}; nothing changed")
    with open(path, "w") as f:
        f.write(src.replace(old, new))
    print(f"patched: {path}")


def main():
    backup = os.path.join(os.path.dirname(ROOT), "ns3_backups", time.strftime("%Y%m%d_%H%M%S"))
    for p in (H, CC):
        with open(p) as f:
            if MARK in f.read():
                continue
        dst = os.path.join(backup, os.path.relpath(p, ROOT))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(p, dst)
        print(f"backup: {dst}")
    # validate both before writing either
    for p, old in ((H, H_OLD), (CC, CC_OLD)):
        with open(p) as f:
            s = f.read()
        if MARK not in s and s.count(old) != 1:
            sys.exit(f"ERROR: expected code not found in {p}; nothing changed")
    patch(H, H_OLD, H_NEW)
    patch(CC, CC_OLD, CC_NEW)


if __name__ == "__main__":
    main()
