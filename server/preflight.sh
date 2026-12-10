#!/usr/bin/env bash
# Read-only inventory. Run on the intended Linux host before installing intake.
set -eu
echo '=== OS ==='
if [ -r /etc/os-release ]; then grep -E '^(ID|VERSION_ID|PRETTY_NAME)=' /etc/os-release || true; fi
echo '=== CPU ==='
getconf _NPROCESSORS_ONLN || true
echo '=== Memory and swap ==='
free -m || true
echo '=== Disk (GiB) ==='
df -hP / "$HOME" /tmp
echo '=== Disk inodes ==='
df -iP / "$HOME" /tmp
echo '=== Runtime ==='
for program in python3 nginx systemctl clamdscan clamscan; do
  if command -v "$program" >/dev/null 2>&1; then
    printf '%s: installed\n' "$program"
  else
    printf '%s: missing\n' "$program"
  fi
done
if command -v python3 >/dev/null 2>&1; then python3 --version; fi
echo '=== Services ==='
if command -v systemctl >/dev/null 2>&1; then
  for service in nginx clamav-daemon clamav-freshclam; do
    printf '%s: ' "$service"; systemctl is-active "$service" 2>/dev/null || true
  done
fi
echo '=== Reserved local ports ==='
if command -v ss >/dev/null 2>&1; then
  for port in 8765 8766; do
    if ss -H -ltn "sport = :$port" | grep -q .; then printf '%s: occupied\n' "$port"; else printf '%s: free\n' "$port"; fi
  done
fi
echo '=== End of read-only inventory ==='
