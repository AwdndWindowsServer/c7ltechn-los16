#!/usr/bin/env python3
"""Patch a boot.img ramdisk so Android's logcat is mirrored into /dev/kmsg.

usage: add_logcap.py <in boot.img> <out boot.img>

Adds /lcapture.sh and appends to /init.rc:
  service lcapture /system/bin/sh /lcapture.sh (class late_start, oneshot, disabled)
  on late-fs: start lcapture
Then /proc/last_kmsg will contain "LC: ..." lines from the boot.
"""
import gzip, io, os, struct, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import bootimg

SERVICE = b"""
# --- dbg: mirror logcat into kernel log (LC: lines in /proc/last_kmsg) ---
service lcapture /system/bin/sh /lcapture.sh
    class late_start
    user root
    oneshot
    disabled

on late-fs
    start lcapture
"""

SCRIPT = b"""#!/system/bin/sh
# main/system/crash/events only: the kernel buffer is already in last_kmsg and
# would otherwise starve the mirror before the interesting errors arrive.
/system/bin/logcat -b main -b system -b crash -b events -v threadtime | while read -r line; do
    printf '<6>LC: %s\\n' "$line" > /dev/kmsg
done
"""


def read_newc(data):
    entries = []
    off = 0
    while off + 110 <= len(data):
        if data[off:off+6] != b'070701':
            raise SystemExit('bad cpio magic at offset %d' % off)
        f = [int(data[off+6+i*8:off+6+(i+1)*8], 16) for i in range(13)]
        ino, mode, uid, gid, nlink, mtime, fsize, dma, dmi, rma, rmi, nsize, chk = f
        name = data[off+110:off+110+nsize-1].decode('utf-8', 'surrogateescape')
        ds = off + ((110 + nsize + 3) & ~3)
        entries.append(dict(name=name, ino=ino, mode=mode, uid=uid, gid=gid,
                            nlink=nlink, mtime=mtime, dma=dma, dmi=dmi,
                            rma=rma, rmi=rmi,
                            data=bytearray(data[ds:ds+fsize])))
        off = ds + ((fsize + 3) & ~3)
        if name == 'TRAILER!!!':
            break
    return entries


def write_newc(entries):
    out = bytearray()
    for e in entries:
        name = e['name'].encode('utf-8', 'surrogateescape') + b'\0'
        data = bytes(e['data'])
        out += b'070701' + b''.join(b'%08x' % v for v in (
            e['ino'], e['mode'], e['uid'], e['gid'], e['nlink'], e['mtime'],
            len(data), e['dma'], e['dmi'], e['rma'], e['rmi'], len(name), 0))
        out += name
        out += b'\0' * (-len(out) % 4)
        out += data
        out += b'\0' * (-len(out) % 4)
    return bytes(out)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    d = open(src, 'rb').read()
    if d[:8] != b'ANDROID!':
        raise SystemExit('not a boot image')
    (ksz, kaddr, rsz, raddr, ssz, saddr, taddr, page, hver, osver) = struct.unpack('<10I', d[8:48])
    cmdline = d[64:64+512].split(b'\0')[0].decode('utf-8', 'replace')
    extra = d[608:608+1024].split(b'\0')[0].decode('utf-8', 'replace')
    base = kaddr - 0x8000
    tmp = tempfile.mkdtemp(prefix='bootpatch.')
    bootimg.unpack(src, tmp)
    rd = open(os.path.join(tmp, 'ramdisk'), 'rb').read()
    if rd[:2] == b'\x1f\x8b':
        raw = gzip.decompress(rd)
    else:
        raw = rd
    entries = read_newc(raw)
    names = [e['name'] for e in entries]
    print('entries:', len(entries), 'has init.rc:', 'init.rc' in names)
    maxino = max(e['ino'] for e in entries)
    # patch init.rc
    for e in entries:
        if e['name'] == 'init.rc':
            if b'lcapture' not in e['data']:
                e['data'] += SERVICE
            else:
                print('init.rc already patched')
    # add lcapture.sh before TRAILER
    entries = [e for e in entries if e['name'] != 'lcapture.sh']
    tr = [e for e in entries if e['name'] == 'TRAILER!!!']
    entries = [e for e in entries if e['name'] != 'TRAILER!!!']
    entries.append(dict(name='lcapture.sh', ino=maxino+1, mode=0o100755, uid=0, gid=0,
                        nlink=1, mtime=0, dma=0, dmi=0, rma=0, rmi=0, data=bytearray(SCRIPT)))
    entries += tr
    newraw = write_newc(entries)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', compresslevel=9, mtime=0) as g:
        g.write(newraw)
    nrd = buf.getvalue()
    nrp = os.path.join(tmp, 'new_ramdisk')
    open(nrp, 'wb').write(nrd)
    print('ramdisk: old gz %d -> new gz %d (raw %d)' % (rsz, len(nrd), len(newraw)))
    out = dst
    args = type('A', (), dict(kernel=os.path.join(tmp, 'kernel'), ramdisk=nrp,
                              cmdline=cmdline, output=out, pagesize=page, base=base,
                              kernel_offset=0x8000, ramdisk_offset=raddr-base,
                              tags_offset=taddr-base, os_version=osver,
                              extra_cmdline=extra, append_seandroid=True))
    bootimg.pack(args)
    print('out size', os.path.getsize(out))


if __name__ == '__main__':
    main()
