#!/bin/bash
# Connect to UNC Supercómputo clusters
# Usage: ./connect.sh [cluster]
#   cluster: mendieta (default), serafin, eulogia, mulatona, jupyter

KEY="${HOME}/.ssh/id_ed25519_ceia"
CLUSTER=${1:-mendieta}
ssh -i "$KEY" "eharriet@${CLUSTER}.ccad.unc.edu.ar"
