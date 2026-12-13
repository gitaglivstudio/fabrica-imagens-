#!/usr/bin/env bash
# Acrescenta ao seu cron o agendamento do Sanctus, SEM apagar nada. Pode rodar de novo sem duplicar.
# Para desligar: crontab -e  e apague o bloco entre "SANCTUS (início)" e "SANCTUS (fim)".
set -e
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$RAIZ/sanctus/agendar.log"
ANTES="$HOME/crontab_antes_sanctus.txt"
crontab -l > "$ANTES" 2>/dev/null || true
if grep -q "SANCTUS (" "$ANTES"; then echo "já instalado; nada a fazer"; exit 0; fi
{
  cat "$ANTES"
  echo "# SANCTUS (início)"
  echo "# aos 17 e 47 de cada hora; só agenda quando abre um período (04:47 e 11:47) e não repete"
  echo "17,47 * * * * cd \"$RAIZ\" && { git pull -q --ff-only; flock -n /tmp/sanctus.lock python3 sanctus/agendar.py; } >> \"$LOG\" 2>&1"
  echo "# SANCTUS (fim)"
} | crontab -
echo "instalado. Cópia do cron anterior: $ANTES. Para ver: crontab -l"
