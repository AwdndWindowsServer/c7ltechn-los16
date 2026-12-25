LOCAL_PATH := $(call my-dir)

ifneq ($(filter c7ltechn,$(TARGET_DEVICE)),)

include $(call all-makefiles-under,$(LOCAL_PATH))

# subdir makefiles change LOCAL_PATH; reset before the prebuilt modules below
LOCAL_PATH := $(call my-dir)

# Boot diagnostics + logcat->kmsg capture helpers (see init.qcom.rc)
include $(CLEAR_VARS)
LOCAL_MODULE := c7diag.sh
LOCAL_MODULE_CLASS := EXECUTABLES
LOCAL_MODULE_TAGS := optional
LOCAL_SRC_FILES := c7diag.sh
LOCAL_MODULE_PATH := $(TARGET_OUT_OPTIONAL_EXECUTABLES)
include $(BUILD_PREBUILT)

include $(CLEAR_VARS)
LOCAL_MODULE := c7capture.sh
LOCAL_MODULE_CLASS := EXECUTABLES
LOCAL_MODULE_TAGS := optional
LOCAL_SRC_FILES := c7capture.sh
LOCAL_MODULE_PATH := $(TARGET_OUT_OPTIONAL_EXECUTABLES)
include $(BUILD_PREBUILT)

endif
