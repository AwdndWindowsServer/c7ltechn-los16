#!/usr/bin/env python3
"""Minimal Android boot image (v0) unpack/pack tool.

usage:
  bootimg.py unpack <boot.img> <outdir>     -> writes kernel, ramdisk, cmdline.txt, info.txt
  bootimg.py pack --kernel K --ramdisk R --cmdline STR --output O
                  [--pagesize 2048] [--base 0x80000000]
                  [--kernel-offset 0x8000] [--ramdisk-offset 0x01000000]
                  [--tags-offset 0x100] [--os-version 0x09000000]
                  [--extra-cmdline STR] [--append-seandroid]
"""
import argparse, hashlib, os, struct, sys

BOOT_MAGIC = b'ANDROID!'
HDR_FMT = '<8s10I16s512s8I1024s'
HDR_SIZE = struct.calcsize(HDR_FMT)   # 1632

def unpack(img_path, outdir):
    data = open(img_path, 'rb').read()
    if data[:8] != BOOT_MAGIC:
        sys.exit('not an android boot image')
    hdr = struct.unpack(HDR_FMT, data[:HDR_SIZE])
    (magic, ksize, kaddr, rsize, raddr, ssize, saddr, taddr, pagesize,
     hdrver, os_ver, name, cmdline, idb, extra) = hdr
    cmdline = cmdline.split(b'\0')[0].decode('utf-8', 'replace')
    extra = extra.split(b'\0')[0].decode('utf-8', 'replace')
    name = name.split(b'\0')[0].decode('utf-8', 'replace')
    if hdrver != 0:
        print('warning: header_version=%d, parsing as v0' % hdrver)
    os.makedirs(outdir, exist_ok=True)
    def pages(n):
        return (n + pagesize - 1) // pagesize * pagesize
    off = pages(HDR_SIZE)
    kernel = data[off:off+ksize]; off += pages(ksize)
    ramdisk = data[off:off+rsize]; off += pages(rsize)
    second = data[off:off+ssize]; off += pages(ssize)
    open(os.path.join(outdir, 'kernel'), 'wb').write(kernel)
    open(os.path.join(outdir, 'ramdisk'), 'wb').write(ramdisk)
    if second:
        open(os.path.join(outdir, 'second'), 'wb').write(second)
    open(os.path.join(outdir, 'cmdline.txt'), 'w').write(cmdline)
    info = dict(pagesize=pagesize, kernel_addr=hex(kaddr), ramdisk_addr=hex(raddr),
                second_addr=hex(saddr), tags_addr=hex(taddr), header_version=hdrver,
                os_version=hex(os_ver), name=name, cmdline=cmdline, extra_cmdline=extra,
                kernel_size=ksize, ramdisk_size=rsize, second_size=ssize,
                base=hex((kaddr - 0x8000) if kaddr >= 0x8000 else 0),
                kernel_offset=hex(kaddr - ((kaddr - 0x8000) if kaddr >= 0x8000 else 0)),
                ramdisk_offset=hex(raddr - ((kaddr - 0x8000) if kaddr >= 0x8000 else 0)),
                tags_offset=hex(taddr - ((kaddr - 0x8000) if kaddr >= 0x8000 else 0)),
                total_size=len(data),
                tail=data[-32:].decode('latin1'))
    open(os.path.join(outdir, 'info.txt'), 'w').write(
        '\n'.join('%s = %s' % kv for kv in info.items()) + '\n')
    for k, v in info.items():
        print('%s = %s' % (k, v))

def pack(app):
    kdata = open(app.kernel, 'rb').read()
    rdata = open(app.ramdisk, 'rb').read()
    pagesize = app.pagesize
    def pages(n):
        return (n + pagesize - 1) // pagesize * pagesize
    kaddr = app.base + app.kernel_offset
    raddr = app.base + app.ramdisk_offset
    taddr = app.base + app.tags_offset
    cmdline = app.cmdline.encode()
    if len(cmdline) > 511:
        sys.exit('cmdline too long')
    hdr = struct.pack(HDR_FMT, BOOT_MAGIC, len(kdata), kaddr, len(rdata), raddr,
                      0, 0, taddr, pagesize, 0, app.os_version,
                      b'', cmdline, b'\0'*32,
                      app.extra_cmdline.encode()[:1023])
    pad = lambda n: b'\0' * (pages(n) - n)
    sha = hashlib.sha1()
    sha.update(hdr[:HDR_SIZE-32-1024-4*8]) if False else None
    # id = sha1(header without id/extra? ) -- standard: sha1 over header up to id,
    # then kernel, ramdisk, second. We keep it simple and standard-ish.
    hdr_wo_id = hdr[:64] + b'\0'*32 + hdr[96:]
    sha = hashlib.sha1()
    sha.update(hdr_wo_id[:64])
    sha.update(kdata); sha.update(rdata)
    digest = sha.digest()
    hdr = hdr[:64] + digest + hdr[96:]
    out = bytearray()
    out += hdr + b'\0' * (pages(HDR_SIZE) - HDR_SIZE)
    out += kdata + pad(len(kdata))
    out += rdata + pad(len(rdata))
    if app.append_seandroid:
        out += b'SEANDROIDENFORCE'
    open(app.output, 'wb').write(bytes(out))
    print('wrote %s (%d bytes) kernel=%d ramdisk=%d pagesize=%d' % (
        app.output, len(out), len(kdata), len(rdata), pagesize))

def main():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest='cmd')
    u = s.add_parser('unpack'); u.add_argument('img'); u.add_argument('outdir')
    k = s.add_parser('pack')
    k.add_argument('--kernel', required=True); k.add_argument('--ramdisk', required=True)
    k.add_argument('--cmdline', required=True); k.add_argument('--output', required=True)
    k.add_argument('--pagesize', type=lambda x: int(x,0), default=2048)
    k.add_argument('--base', type=lambda x: int(x,0), default=0x80000000)
    k.add_argument('--kernel-offset', type=lambda x: int(x,0), default=0x8000)
    k.add_argument('--ramdisk-offset', type=lambda x: int(x,0), default=0x01000000)
    k.add_argument('--tags-offset', type=lambda x: int(x,0), default=0x100)
    k.add_argument('--os-version', type=lambda x: int(x,0), default=0x09000000)
    k.add_argument('--extra-cmdline', default='')
    k.add_argument('--append-seandroid', action='store_true')
    a = p.parse_args()
    if a.cmd == 'unpack': unpack(a.img, a.outdir)
    elif a.cmd == 'pack': pack(a)

if __name__ == '__main__':
    main()
