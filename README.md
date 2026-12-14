# c7ltechn LOS16 port (Samsung Galaxy C7 SM-C7000)

Port of **LineageOS 16.0 (Android 9)** to Samsung Galaxy C7 (`c7ltechn`, msm8953).

- Kernel: Samsung stock **3.18.24** (`ai94iq/android_kernel_c7lte`, branch `oreo`, `c7lte_chn_open_defconfig`)
- Vendor blobs: `tunasahinn/vendor_samsung_c7ltechn` (C7000ZCS3CRJ1)
- Donor system: LineageOS 16.0 mido `lineage-16.0-20200407-nightly-mido-signed.zip`
- Recovery for flashing: `c7-flash-tools` (`recovery.tar.md5`, PBRP)

Workflow `.github/workflows/kernel.yml` builds the C7 3.18 kernel on GitHub Actions.
