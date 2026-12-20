#!/bin/bash
set -eu
cd "$(dirname "$0")"
bash run.sh 1 5 quota full
bash run.sh 2 5 full quota
bash run.sh 1 15 full quota
bash run.sh 2 15 quota full
bash run.sh 1 120 full quota lift focus
bash run.sh 2 120 focus lift quota full
