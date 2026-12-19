#!/usr/bin/env python3
"""Patch Samsung C7 Oreo (3.18) kernel tree so it builds with modern GCC."""
import os, re, sys, glob

root = sys.argv[1] if len(sys.argv) > 1 else 'ksrc'

def rd(p):
    return open(p, encoding='utf-8', errors='surrogateescape').read()

def wr(p, s):
    open(p, 'w', encoding='utf-8', errors='surrogateescape').write(s)

def sub(rel, pat, rep, count=0, flags=0):
    p = os.path.join(root, rel)
    if not os.path.exists(p):
        print('MISS', rel); return
    s = rd(p)
    s2, n = re.subn(pat, rep, s, count=count, flags=flags)
    if n:
        wr(p, s2); print('PATCH', rel, n)
    else:
        print('NOMATCH', rel, pat[:60])

# --- secgetspf (Samsung build-config helper, not present in the source drop)
sub('net/wireless/Makefile',
    r'\$\(shell secgetspf SEC_PRODUCT_FEATURE_WLAN_SUPPORT_MOBILEAP_WIFISHARING_LITE\)',
    '$(shell echo)')

# --- rndis trace header include
sub('drivers/net/ethernet/msm/Makefile',
    r'^obj-\$\(CONFIG_RNDIS_IPA\) \+= rndis_ipa\.o',
    'CFLAGS_rndis_ipa.o := -I$(src)\nobj-$(CONFIG_RNDIS_IPA) += rndis_ipa.o',
    flags=re.M)

# --- ipa trace header include
for m in ('drivers/platform/msm/ipa/ipa_v2/Makefile', 'drivers/platform/msm/ipa/ipa_v3/Makefile'):
    sub(m, r'^(ipat-y := ipa\.o|ipa-y := ipa\.o)',
        r'CFLAGS_ipa.o := -I$(src)\n\1', flags=re.M)

# --- prima nv template: sizeof(uint16) added to an extern-object address is not
#     a compile-time constant for GCC >= 6. Use the plain field address instead.
p = os.path.join(root, 'drivers/net/wireless/prima/CORE/VOSS/src/wlan_nv_template_builtin.c')
if os.path.exists(p):
    s = rd(p)
    s2 = re.sub(r'\(\s*\(char \*\)&\(([^()]+)\)\s*\+\s*sizeof\(uint16\)\s*\)', r'(char *)&(\1)', s)
    if s2 != s:
        wr(p, s2); print('PATCH prima nv sizeof')
    else:
        print('NOMATCH prima nv sizeof')
else:
    print('MISS prima nv')

# --- <trace/define_trace.h> emits `#include "<TRACE_INCLUDE_PATH>/<file>.h"`,
#     resolved relative to include/trace/. Vendor headers that use
#     `#define TRACE_INCLUDE_PATH .` therefore need the real relative path.
tdir = os.path.join(root, 'include/trace')
os.makedirs(tdir, exist_ok=True)
n = 0
for f in glob.glob(os.path.join(root, '**', '*trace*.h'), recursive=True):
    d = os.path.dirname(f)
    if os.path.abspath(d) == os.path.abspath(tdir):
        continue
    rel = os.path.relpath(d, tdir)
    s = rd(f)
    if re.search(r'^#define[ \t]+TRACE_INCLUDE_PATH[ \t]+\.\s*$', s, re.M):
        s = re.sub(r'^#define[ \t]+TRACE_INCLUDE_PATH[ \t]+\.\s*$',
                   '#define TRACE_INCLUDE_PATH %s' % rel, s, flags=re.M)
        wr(f, s); n += 1
print('trace include path patched:', n)

# --- u_f.h lives in drivers/usb/gadget/, but android.c pulls f_midi.c in through
#     a quoted include, so add the directories to the include path.
for mk in ('drivers/usb/gadget/Makefile',):
    sub(mk, r'^', 'ccflags-y += -I$(srctree)/drivers/usb/gadget -I$(srctree)/drivers/usb/gadget/function\n', count=1)
# --- msm_dba.c includes <msm_dba_internal.h> (angle brackets) from its own dir
sub('drivers/video/msm/msm_dba/Makefile', r'^', 'ccflags-y += -I$(srctree)/drivers/video/msm/msm_dba\n', count=1)

# --- C7 DT fstab marks /system as fsmgr_flags "wait,verify". Android 9's
#     first-stage init mounts /system through this node; our image has no
#     dm-verity metadata, so switch the flag to plain "wait".
n_dts = 0
for f in glob.glob(os.path.join(root, 'arch/arm64/boot/dts/samsung/msm8953/msm8953-sec-c7lte_chn-r*.dts')):
    s2 = rd(f)
    if 'fsmgr_flags = "wait,verify"' in s2:
        wr(f, s2.replace('fsmgr_flags = "wait,verify"', 'fsmgr_flags = "wait"'))
        n_dts += 1
print('dts verity flag patched:', n_dts)

# --- C7: sec_debug_summary_set_rtb_info() stores 64-bit values at a
#     non-8-aligned offset (0x142c) inside the SMEM ioremap, which is Device
#     memory -> alignment fault (ESR 0x96000061) in pid 1 at 0.69s -> panic
#     -> watchdog reset loop.  Skip that call.
sub('drivers/debug/sec_debug_summary.c',
    r'^\tsec_debug_summary_set_rtb_info\(secdbg_apss\);',
    r'\t/* C7 ROM: unaligned SMEM store causes alignment fault; skipped */',
    flags=re.M)

# --- Modern GCC (>= 7) store-merging turns adjacent u32 stores into one
#     64-bit store.  Samsung/Qcom ioremap'd SMEM structs are 4-byte aligned,
#     so the merged store is unaligned; SMEM is mapped Device-nGnRE and
#     ARM64 faults on unaligned Device accesses (ESR 0x96000061, sec_debug
#     summary @0.68s, smp2p_init_header @0.80s).  Disable the pass.
_mk = os.path.join(root, 'Makefile')
_ms = rd(_mk)
if '-fno-store-merging' not in _ms:
    wr(_mk, _ms + '\nKBUILD_CFLAGS += -fno-store-merging\n')
    print('KBUILD_CFLAGS += -fno-store-merging')
