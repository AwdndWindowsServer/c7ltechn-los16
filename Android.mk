LOCAL_PATH := $(call my-dir)

ifneq ($(filter c7ltechn,$(TARGET_DEVICE)),)

# Boot diagnostics + logcat->kmsg capture helpers (see init.qcom.rc).
# Declared before all-makefiles-under: $(call my-dir) can only be used before
# any other makefile include, and subdir makefiles overwrite LOCAL_PATH.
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

include $(call all-makefiles-under,$(LOCAL_PATH))

endif
