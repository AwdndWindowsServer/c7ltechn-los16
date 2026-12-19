# c7ltechn — Samsung Galaxy C7 (SM-C7000) LineageOS 16 源码构建

目标：用 **LineageOS 16.0（Android 9）源码**为三星 Galaxy C7（SM-C7000 / c7ltechn，msm8953）构建卡刷包，并在其基础上修好相机。

## 仓库内容
- `.github/workflows/kernel.yml` — 编译 Samsung 3.18 内核（Image.gz-dtb）
- `fix_kernel.py` — 内核源码补丁（编译适配 + C7 dts fstab etc.）
- 设备树 `device/samsung/c7ltechn`、vendor 树、`build-rom.yml` — 见后续提交

## 已放弃
- mido（红米 Note 4）移植路线及配套工具（pack/sdat2img/img2sdat/odin/publish 工作流）已删除
