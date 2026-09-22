#!/bin/bash
echo "=== Slice Topology: 3 gNBs, 51 UEs, 3 Slice Types ==="

./ns3 run "scratch/scenario-slice \
  --RngRun=333 \
  --simTime=300 \
  --configuration=0 \
  --ues=17 \
  --trafficModel=3 \
  --enableTraces=1 \
  --e2lteEnabled=1 \
  --e2nrEnabled=1 \
  --e2du=1 \
  --e2cuUp=1 \
  --e2cuCp=1 \
  --enableE2FileLogging=1 \
  --reducedPmValues=0 \
  --basicCellId=1 \
  --indicationPeriodicity=0.02 \
  --outageThreshold=-5.0 \
  --handoverMode=DynamicTtt \
  --minSpeed=2.0 \
  --maxSpeed=4.0 \
  --numberOfRaPreambles=52 \
  --rlcAmEnabled=false \
  --bufferSize=10 \
  --dataRate=0 \
  --controlFileName=es_actions_for_ns3.csv \
  --heuristicType=0 \
  --probOn=0.6038 \
  --probIdle=0.3854 \
  --probSleep=0.0107 \
  --probOff=0.2 \
  --sinrTh=73.0 \
  --bsOn=3 \
  --bsIdle=0 \
  --bsSleep=0 \
  --bsOff=0 \
  --nBsNoUesAlloc=-1 \
  --positionAllocator=0" 2>&1 | tee scenario-slice-log.txt

echo "=== Simulation Done ==="
