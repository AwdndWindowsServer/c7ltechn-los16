#!/system/bin/sh
# One-shot boot diagnostics -> /dev/kmsg ("DIAG:" lines in /proc/last_kmsg)
k() { printf '<6>DIAG: %s\n' "$1" > /dev/kmsg 2>/dev/null; }
k "=== c7 boot diag build=$(getprop ro.build.display.id) hardware=$(getprop ro.hardware) egl=$(getprop ro.hardware.egl)"
k "zygote=$(getprop ro.zygote) vndk=$(getprop ro.vndk.version) lite=$(getprop ro.vndk.lite)"
ls -l /dev/ion /dev/kgsl-3d0 /dev/kgsl-2d0 /dev/gpu /dev/graphics/fb0 /dev/mdss_rotator /dev/mdss_fb0 /dev/binder /dev/hwbinder /dev/vndbinder 2>&1 | while IFS= read -r l; do k "$l"; done
ls -l /vendor/lib64/hw/android.hardware.graphics.composer@2.1-impl.so /vendor/lib64/hw/hwcomposer.msm8953.so /vendor/lib64/hw/gralloc.msm8953.so /vendor/bin/hw/android.hardware.graphics.composer@2.1-service 2>&1 | while IFS= read -r l; do k "$l"; done
getprop | grep -E 'init\.svc\.(vendor\.hwcomposer|vendor\.display|android\.hardware\.graphics)' | while IFS= read -r l; do k "$l"; done
