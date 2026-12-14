#!/bin/zsh
# Standardized 10-second Perfetto android.power wattage & temperature benchmark over ADB.
set -eu

DURATION_MS="${1:-10000}"
SERIAL="${2:-$(adb devices | awk 'NR>1 && $2=="device" {print $1; exit}')}"
if [[ -z "$SERIAL" ]]; then
  echo "No authorized ADB device found." >&2
  exit 1
fi

adb -s "$SERIAL" shell "cat <<'EOF' | perfetto --txt -c - -o /data/misc/perfetto-traces/revival_power.pftrace
buffers: { size_kb: 4096 fill_policy: RING_BUFFER }
data_sources: {
  config {
    name: \"android.power\"
    android_power_config {
      battery_poll_ms: 250
      battery_counters: BATTERY_COUNTER_CURRENT
    }
  }
}
duration_ms: ${DURATION_MS}
EOF" >/dev/null

TMP=$(mktemp "${TMPDIR:-/tmp}/revival_power.XXXXXXXX")
trap 'rm -f -- "$TMP"' EXIT
adb -s "$SERIAL" pull /data/misc/perfetto-traces/revival_power.pftrace "$TMP" >/dev/null
VOLT_MV=$(adb -s "$SERIAL" shell dumpsys battery | awk '/^[[:space:]]*voltage:/ {print $2; exit}' | tr -d '\r')
TEMP_D=$(adb -s "$SERIAL" shell dumpsys battery | awk '/^[[:space:]]*temperature:/ {print $2; exit}' | tr -d '\r')

python3 - "$TMP" "$VOLT_MV" "$TEMP_D" <<'PY'
import sys
data = open(sys.argv[1], 'rb').read()
volt = float(sys.argv[2]) / 1000.0
temp = float(sys.argv[3]) / 10.0
def rv(buf, i):
    v = s = 0
    while True:
        b = buf[i]; i += 1
        v |= (b & 0x7f) << s
        if not (b & 0x80): return v, i
        s += 7
def pm(buf, s, e):
    i = s; out = []
    while i < e:
        tag, i = rv(buf, i); fn, wt = tag >> 3, tag & 7
        if wt == 0: v, i = rv(buf, i); out.append((fn, wt, v))
        elif wt == 1: out.append((fn, wt, buf[i:i+8])); i += 8
        elif wt == 2: ln, i = rv(buf, i); out.append((fn, wt, (i, i+ln))); i += ln
        elif wt == 5: out.append((fn, wt, buf[i:i+4])); i += 4
        else: break
    return out
cur_ua = []
for fn, wt, val in pm(data, 0, len(data)):
    if fn == 1 and wt == 2:
        for pfn, pwt, pval in pm(data, val[0], val[1]):
            if pfn == 38 and pwt == 2:
                for bfn, bwt, bval in pm(data, pval[0], pval[1]):
                    if bfn == 3 and bwt == 0:
                        if bval >= (1<<63): bval -= (1<<64)
                        cur_ua.append(bval)
if cur_ua:
    mean_ma = sum(abs(x) for x in cur_ua) / len(cur_ua) / 1000.0
    peak_ma = max(abs(x) for x in cur_ua) / 1000.0
    watts = mean_ma * volt / 1000.0
    print(f"Samples={len(cur_ua)} | Avg={mean_ma:.1f} mA (Peak {peak_ma:.1f} mA) @ {volt:.3f} V => {watts:.2f} W | Temp={temp:.1f} C")
else:
    sys.exit("No BatteryCounters samples collected.")
PY
