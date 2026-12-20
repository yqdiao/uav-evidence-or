#!/bin/bash
# Run the follow-up experiments *after* the initial suite. Never mix multiple batches.
set -eu
cd "$(dirname "$0")"
bash run.sh 1 5 lift focus
bash run.sh 2 5 focus lift
bash run.sh 1 15 focus lift
bash run.sh 2 15 lift focus
bash run.sh 1 60 quota focus lift full
bash run.sh 2 60 full lift focus quota
bash run.sh 1 120 broad
bash run.sh 2 120 broad
