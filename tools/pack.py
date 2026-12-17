#!/usr/bin/env python3
"""Assemble a C7 (c7ltechn) flashable ROM from a mido LineageOS 16 donor.

Pipeline (runs as root in CI):
  1. unpack donor zip, brotli + sdat2img -> system.img
  2. resize system.img to the C7 system partition size
  3. mount it, merge vendor, overlay C7 proprietary files, patch props/fstab
  4. build boot.img from the C7 kernel + donor ramdisk
  5. img2sdat -> brotli -> flashable zip
"""
import argparse, glob, os, re, shutil, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SDAT2IMG = os.path.join(HERE, 'sdat2img.py')
BOOTIMG = os.path.join(HERE, 'bootimg.py')

C7_PARTITIONS = {'boot', 'recovery', 'system', 'userdata', 'cache', 'efs',
                 'apnhlos', 'modem', 'dsp', 'misc', 'hidden', 'persdata'}
C7_STOCK_CMDLINE = ('console=null androidboot.hardware=qcom msm_rtb.filter=0x237 '
                    'ehci-hcd.park=3 androidboot.bootdevice=7824900.sdhci '
                    'lpm_levels.sleep_disabled=1 androidboot.selinux=permissive '
                    'console=tty0 ignore_loglevel loglevel=7 sec_debug.enable=1 sec_debug.enable_user=1')


def sh(cmd, cwd=None, check=True):
    print('+', ' '.join(cmd), flush=True)
    rc = subprocess.run(cmd, cwd=cwd).returncode
    if check and rc != 0:
        raise SystemExit('FAILED (%d): %s' % (rc, ' '.join(cmd)))
    return rc


def find_fstab(files):
    return files


def unpack_donor(zip_path, outdir):
    z = zipfile.ZipFile(zip_path)
    names = z.namelist()
    print('donor entries (%d):' % len(names))
    for n in sorted(names):
        info = z.getinfo(n)
        print('  %10d  %s' % (info.file_size, n))
    z.extractall(outdir)


def img_from_dat(part, d):
    dat_br = os.path.join(d, part + '.new.dat.br')
    dat = os.path.join(d, part + '.new.dat')
    tl = os.path.join(d, part + '.transfer.list')
    if not os.path.exists(dat_br):
        return None
    sh(['brotli', '-d', '-f', '-o', dat, dat_br])
    out = os.path.join(d, part + '.img')
    sh(['python3', SDAT2IMG, tl, dat, out], cwd=d)
    print('%s.img = %d bytes' % (part, os.path.getsize(out)))
    return out


def resize_img(img, size):
    cur = os.path.getsize(img)
    print('resize %s: %d -> %d' % (img, cur, size))
    with open(img, 'r+b') as f:
        f.truncate(size)
    sh(['e2fsck', '-fy', img], check=False)
    sh(['resize2fs', img], check=False)
    sh(['e2fsck', '-fy', img], check=False)


def patch_fstab_text(path, log=print):
    lines = open(path, errors='ignore').read().splitlines()
    keep = []
    changed = False
    for ln in lines:
        st = ln.strip()
        if not st or st.startswith('#'):
            keep.append(ln); continue
        if re.search(r'by-name/(cust|persist|persistents)\b', st):
            log('  drop:', st[:100]); changed = True; continue
        parts = st.split()
        if len(parts) >= 2 and parts[1] == '/vendor':
            log('  drop vendor mount:', st[:100]); changed = True; continue
        keep.append(ln)
    if changed or True:
        open(path, 'w').write('\n'.join(keep) + '\n')
    return keep


def patch_ramdisk(bdir, log=print):
    rd = os.path.join(bdir, 'ramdisk')
    rdir = os.path.join(bdir, 'ramdisk_dir')
    if os.path.exists(rdir):
        shutil.rmtree(rdir)
    os.makedirs(rdir, exist_ok=True)
    head = open(rd, 'rb').read(2)
    if head == b'\x1f\x8b':
        sh(['sh', '-c', 'gzip -dc %s | (cd %s && cpio -idm --quiet)' % (rd, rdir)])
    else:
        sh(['sh', '-c', '(cd %s && cpio -idm --quiet < %s)' % (rdir, rd)])
    fstabs = sorted(glob.glob(os.path.join(rdir, '**', 'fstab*'), recursive=True))
    log('ramdisk fstab files: %s' % fstabs)
    for f in fstabs:
        log('--- %s ---' % f)
        keep = patch_fstab_text(f, log)
        log('\n'.join(keep))
    vs = os.path.join(rdir, 'vendor')
    if not os.path.lexists(vs):
        os.symlink('/system/vendor', vs)
        log('ramdisk: added /vendor -> /system/vendor symlink')
    sh(['sh', '-c', 'cd %s && find . | cpio -o -H newc --quiet | gzip -9 > %s.new' % (rdir, rd)])
    os.replace(rd + '.new', rd)
    return fstabs



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--donor', required=True, help='mido LOS16 zip')
    ap.add_argument('--vendor-repo', required=True, help='dir of vendor_samsung_c7ltechn')
    ap.add_argument('--kernel', required=True, help='Image.gz-dtb')
    ap.add_argument('--workdir', default='packwork')
    ap.add_argument('--outdir', default='out')
    ap.add_argument('--system-size', type=lambda x: int(x, 0), default=3770679296)
    ap.add_argument('--release-name', default='c7-los16')
    a = ap.parse_args()

    work = os.path.abspath(a.workdir)
    out = os.path.abspath(a.outdir)
    os.makedirs(work, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    donor_dir = os.path.join(work, 'donor')
    os.makedirs(donor_dir, exist_ok=True)

    unpack_donor(a.donor, donor_dir)

    sysimg = img_from_dat('system', donor_dir)
    if not sysimg:
        raise SystemExit('no system.new.dat.br in donor')
    venimg = img_from_dat('vendor', donor_dir)
    resize_img(sysimg, a.system_size)

    mnt = os.path.join(work, 'mnt')
    os.makedirs(mnt, exist_ok=True)
    sh(['mount', '-o', 'loop,rw', sysimg, mnt])
    try:
        listing = sorted(os.listdir(mnt))
        print('system root: %s' % ' '.join(listing[:60]))
        sar = os.path.exists(os.path.join(mnt, 'system', 'build.prop'))
        print('system-as-root layout: %s' % sar)
        sysroot = os.path.join(mnt, 'system') if sar else mnt
        # donor uses a separate /vendor partition and leaves a symlink
        # `vendor -> /vendor` in the system image. C7 has no vendor partition,
        # so replace the symlink with a real directory.
        if os.path.islink(os.path.join(mnt, 'vendor')):
            print('note: /vendor is a symlink ->', os.readlink(os.path.join(mnt, 'vendor')))
            os.unlink(os.path.join(mnt, 'vendor'))
        vendor_root = os.path.join(mnt, 'vendor') if sar else os.path.join(sysroot, 'vendor')
        if os.path.islink(vendor_root):
            os.unlink(vendor_root)
        if not os.path.isdir(vendor_root):
            os.makedirs(vendor_root, exist_ok=True)
        print('vendor_root:', vendor_root)

        if venimg:
            vmnt = os.path.join(work, 'vmnt')
            os.makedirs(vmnt, exist_ok=True)
            sh(['mount', '-o', 'loop,ro', venimg, vmnt])
            sh(['rsync', '-a', vmnt + '/', vendor_root + '/'])
            sh(['umount', vmnt])
        # ---- C7 proprietary overlay from vendor repo
        vmk = os.path.join(a.vendor_repo, 'c7ltechn-vendor.mk')
        if not os.path.exists(vmk):
            cands = glob.glob(os.path.join(a.vendor_repo, '*-vendor.mk'))
            if not cands:
                raise SystemExit('no *-vendor.mk in %s' % a.vendor_repo)
            vmk = cands[0]
        n = 0
        unknown = []
        for ln in open(vmk, errors='ignore'):
            ln = ln.strip()
            m = re.match(r'^vendor/samsung/c7ltechn/proprietary/([^:]+):(.+)$', ln)
            if not m:
                continue
            src, dst = m.group(1), m.group(2).rstrip('\\').strip()
            srcf = os.path.join(a.vendor_repo, 'proprietary', src)
            if not os.path.exists(srcf):
                srcf = os.path.join(a.vendor_repo, src)
            if dst.startswith('system/'):
                tgt = os.path.join(sysroot, dst[len('system/'):])
            elif dst.startswith('$(TARGET_COPY_OUT_VENDOR)/'):
                tgt = os.path.join(vendor_root, dst[len('$(TARGET_COPY_OUT_VENDOR)/'):])
            elif dst.startswith('vendor/'):
                tgt = os.path.join(vendor_root, dst[len('vendor/'):])
            else:
                unknown.append(dst)
                continue
            if not os.path.exists(srcf):
                print('missing source', srcf)
                continue
            os.makedirs(os.path.dirname(tgt), exist_ok=True)
            if os.path.islink(tgt):
                os.unlink(tgt)
            elif os.path.isdir(tgt) and not os.path.islink(tgt):
                shutil.rmtree(tgt)
            try:
                shutil.copy2(srcf, tgt)
                n += 1
            except OSError as e:
                print('copy failed', srcf, '->', tgt, ':', e)
        print('copied %d proprietary files' % n)
        if unknown:
            print('unknown destinations:', len(unknown), unknown[:10])

        # ---- props
        for prop in (os.path.join(sysroot, 'build.prop'), os.path.join(vendor_root, 'build.prop')):
            if not os.path.exists(prop):
                continue
            s = open(prop, errors='ignore').read()
            old = s
            for k, v in (('ro.product.device', 'c7ltechn'), ('ro.product.name', 'c7ltechn'),
                         ('ro.product.model', 'SM-C7000'), ('ro.build.product', 'c7ltechn'),
                         ('ro.product.brand', 'samsung'), ('ro.product.manufacturer', 'samsung')):
                if re.search(r'^%s=' % re.escape(k), s, re.M):
                    s = re.sub(r'^%s=.*$' % re.escape(k), '%s=%s' % (k, v), s, flags=re.M)
                else:
                    s += '\n%s=%s\n' % (k, v)
            open(prop, 'w').write(s)
            print('props patched:', prop)

        # ---- fstab: drop entries for partitions C7 does not have
        bp = os.path.join(sysroot, 'build.prop')
        if os.path.exists(bp):
            print('treble props:', [l for l in open(bp, errors='ignore').read().splitlines()
                                    if re.search(r'treble|vndk|vendor|hardware', l)])
        fstabs = []
        for base in (sysroot, vendor_root):
            for pat in ('etc/fstab*', 'rootdir/etc/fstab*', 'vendor/etc/fstab*'):
                fstabs += glob.glob(os.path.join(base, pat))
        fstabs = sorted(set(fstabs))
        print('fstab files:', fstabs)
        for f in fstabs:
            lines = open(f, errors='ignore').read().splitlines()
            keep = []
            for ln in lines:
                st = ln.strip()
                if not st or st.startswith('#'):
                    keep.append(ln); continue
                if re.search(r'by-name/(cust|persist|persistents|config|dsp|modem)\b', st):
                    print('  drop:', st[:100]); continue
                ln = ln.replace('/devices/soc/7864900.sdhci', '/devices/soc/7824900.sdhci')
                ln = ln.replace('/devices/platform/soc/7864900.sdhci', '/devices/platform/soc/7824900.sdhci')
                st = ln.strip()
                parts = st.split()
                if len(parts) >= 2 and parts[1] == '/vendor':
                    print('  drop vendor mount:', st[:100]); continue
                keep.append(ln)
            open(f, 'w').write('\n'.join(keep) + '\n')
            print('--- %s ---' % f)
            print('\n'.join(keep))
    finally:
        sh(['sync'])
        sh(['umount', mnt], check=False)

    sh(['e2fsck', '-fy', sysimg], check=False)

    # ---- img2sdat
    tool = os.path.join(work, 'img2sdat')
    local_tool = os.path.join(HERE, 'img2sdat')
    if os.path.exists(os.path.join(local_tool, 'img2sdat.py')):
        tool = local_tool
        print('using bundled img2sdat:', tool)
    elif not os.path.exists(os.path.join(tool, 'img2sdat.py')):
        os.makedirs(tool, exist_ok=True)
        for f in ('img2sdat.py', 'blockimgdiff.py', 'sparse_img.py', 'rangelib.py', 'common.py'):
            sh(['curl', '-fsSL', '-o', os.path.join(tool, f),
                'https://raw.githubusercontent.com/xpirt/img2sdat/master/' + f])
    # transfer list version from the donor
    tl = os.path.join(donor_dir, 'system.transfer.list')
    ver = '4'
    if os.path.exists(tl):
        ver = open(tl, errors='ignore').readline().strip() or '4'
    print('transfer list version:', ver)
    sdat = os.path.join(work, 'sdat')
    os.makedirs(sdat, exist_ok=True)
    sh(['python3', os.path.join(tool, 'img2sdat.py'), sysimg, '-o', sdat, '-v', ver, '-p', 'system'])
    dat = os.path.join(sdat, 'system.new.dat')
    print('sdat files:', sorted(os.listdir(sdat)))
    sh(['brotli', '-q', '9', '-f', '-o', dat + '.br', dat])

    # ---- boot.img
    bd = os.path.join(work, 'boot')
    os.makedirs(bd, exist_ok=True)
    donor_boot = os.path.join(donor_dir, 'boot.img')
    donor_bootdir = os.path.join(work, 'donor_boot')
    sh(['python3', BOOTIMG, 'unpack', donor_boot, donor_bootdir])
    info = {}
    for l in open(os.path.join(donor_bootdir, 'info.txt')):
        if ' = ' in l:
            k, v = l.split(' = ', 1)
            info[k.strip()] = v.strip()
    print('donor boot info:', info)
    rd_fstabs = patch_ramdisk(donor_bootdir)
    boot_out = os.path.join(work, 'boot.img')
    sh(['python3', BOOTIMG, 'pack',
        '--kernel', a.kernel,
        '--ramdisk', os.path.join(donor_bootdir, 'ramdisk'),
        '--cmdline', C7_STOCK_CMDLINE,
        '--output', boot_out,
        '--pagesize', '2048',
        '--base', '0x80000000',
        '--kernel-offset', '0x8000',
        '--ramdisk-offset', '0x02000000',
        '--tags-offset', '0x01e00000',
        '--os-version', '0x09000000',
        '--append-seandroid'])

    # ---- zip
    zdir = os.path.join(work, 'ziproot')
    if os.path.exists(zdir):
        shutil.rmtree(zdir)
    os.makedirs(os.path.join(zdir, 'META-INF', 'com', 'google', 'android'), exist_ok=True)
    src_meta = os.path.join(donor_dir, 'META-INF', 'com', 'google', 'android')
    for f in ('update-binary',):
        if os.path.exists(os.path.join(src_meta, f)):
            shutil.copy2(os.path.join(src_meta, f), os.path.join(zdir, 'META-INF', 'com', 'google', 'android', f))
    updater = '''ui_print("-----------------------------------------");
ui_print("  C7 LineageOS 16 (Android 9)  ");
ui_print("-----------------------------------------");
show_progress(0.6, 0);
block_image_update("/dev/block/bootdevice/by-name/system", package_extract_file("system.transfer.list"), "system.new.dat.br", "system.patch.dat") || abort("E1001: Failed to update system image.");
show_progress(0.3, 0);
package_extract_file("boot.img", "/dev/block/bootdevice/by-name/boot");
show_progress(0.1, 10);
set_progress(1.0);
ui_print("Installation complete.");
'''
    open(os.path.join(zdir, 'META-INF', 'com', 'google', 'android', 'updater-script'), 'w').write(updater)
    shutil.copy2(dat + '.br', os.path.join(zdir, 'system.new.dat.br'))
    shutil.copy2(os.path.join(sdat, 'system.transfer.list'), os.path.join(zdir, 'system.transfer.list'))
    shutil.copy2(boot_out, os.path.join(zdir, 'boot.img'))
    open(os.path.join(zdir, 'system.patch.dat'), 'wb').close()
    zname = os.path.join(out, 'lineage-16.0-c7ltechn-%s.zip' % a.release_name)
    sh(['zip', '-r', '-9', zname, 'META-INF', 'system.new.dat.br', 'system.transfer.list', 'system.patch.dat', 'boot.img'], cwd=zdir)
    shutil.copy2(boot_out, os.path.join(out, 'boot.img'))
    print('DONE', zname, os.path.getsize(zname))


if __name__ == '__main__':
    main()
