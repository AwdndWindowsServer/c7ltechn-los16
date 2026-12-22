LOCAL_PATH := $(call my-dir)

ifneq ($(filter c7ltechn,$(TARGET_DEVICE)),)

include $(call all-makefiles-under,$(LOCAL_PATH))

endif
