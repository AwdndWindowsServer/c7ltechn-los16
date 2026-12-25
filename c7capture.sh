#!/system/bin/sh
# Mirror logcat (main/system/crash/events) into /dev/kmsg as "LC:" lines
# so the last boot's userland errors survive in /proc/last_kmsg.
/system/bin/logcat -b main -b system -b crash -b events -v threadtime | while IFS= read -r line; do
    printf '<6>LC: %s\n' "$line" > /dev/kmsg
done
