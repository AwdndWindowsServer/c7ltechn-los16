$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base_telephony.mk)

$(call inherit-product, device/samsung/c7ltechn/device.mk)
$(call inherit-product, vendor/lineage/config/common_full_phone.mk)

PRODUCT_DEVICE := c7ltechn
PRODUCT_NAME := lineage_c7ltechn
PRODUCT_BRAND := samsung
PRODUCT_MODEL := SM-C7000
PRODUCT_MANUFACTURER := samsung
TARGET_VENDOR := samsung
BOARD_VENDOR := samsung

PRODUCT_GMS_CLIENTID_BASE := android-samsung

PRODUCT_BUILD_PROP_OVERRIDES += \
    PRIVATE_BUILD_DESC="c7ltechn-user 8.0.0 R16NW C7000ZCS3CRJ1 release-keys"

BUILD_FINGERPRINT := "samsung/c7ltechn/c7ltechn:8.0.0/R16NW/C7000ZCS3CRJ1:user/release-keys"

# Non-treble bring-up: no HIDL HALs declared yet
PRODUCT_ENFORCE_VINTF_MANIFEST_OVERRIDE := false
