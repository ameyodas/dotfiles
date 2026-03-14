#!/usr/bin/env bash

mode=$(powerprofilesctl get)

case "$mode" in
power-saver)
  echo "Eco" # "󰾆" # turtle / eco
  ;;
balanced)
  echo "Bal" # "󰓅" # balanced scale
  ;;
performance)
  echo "Perf" # "󰓡" # rocket / performance
  ;;
esac
