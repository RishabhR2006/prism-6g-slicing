#!/bin/bash
cd ~/oran-project

cp ~/slice-ml-env/data_loader.py .
cp ~/slice-ml-env/feature_engineering.py .
cp ~/slice-ml-env/lstm_train.py .
cp ~/slice-ml-env/anomaly_detector.py .
cp ~/slice-ml-env/anomaly_trigger.py .
cp ~/slice-ml-env/end_to_end_test.py .
cp ~/slice-ml-env/sim_config.py .
cp ~/slice-ml-env/apply_config.py .
cp ~/slice-ml-env/slice_mapper.py .
cp ~/slice-ml-env/models/*.json . 2>/dev/null
cp ~/slice-ml-env/models/*.png  . 2>/dev/null
cp ~/ns-3-mmwave-oran/scratch/scenario-slice.cc .
cp ~/ns-3-mmwave-oran/run-scenario-slice.sh .

git add .
git commit -m "Update: $(date '+%Y-%m-%d %H:%M') — ${1:-auto update}"
git push origin main
echo "✅ Pushed to GitHub!"
