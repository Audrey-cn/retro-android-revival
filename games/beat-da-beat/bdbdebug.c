/* ARM64 JNI -> Unity IL2CPP runtime bridge for Beat Da Beat.
 * Uses standard exported il2cpp_* C APIs (zero hardcoded offsets, zero libil2cpp.so edits)
 * to discover and invoke the game's built-in SROptions / CheatManager & UnityEngine.Time APIs. */
#include <jni.h>
#include <dlfcn.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <stdio.h>
#include <android/log.h>

#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, "BdbDebug", __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, "BdbDebug", __VA_ARGS__)

typedef void* (*il2cpp_domain_get_t)(void);
typedef void** (*il2cpp_domain_get_assemblies_t)(void* domain, size_t* size);
typedef void* (*il2cpp_assembly_get_image_t)(void* assembly);
typedef const char* (*il2cpp_image_get_name_t)(void* image);
typedef void* (*il2cpp_class_from_name_t)(void* image, const char* ns, const char* name);
typedef void* (*il2cpp_class_get_methods_t)(void* klass, void** iter);
typedef void* (*il2cpp_class_get_method_from_name_t)(void* klass, const char* name, int argsCount);
typedef const char* (*il2cpp_method_get_name_t)(void* method);
typedef uint32_t (*il2cpp_method_get_param_count_t)(void* method);
typedef void* (*il2cpp_class_get_fields_t)(void* klass, void** iter);
typedef void* (*il2cpp_class_get_field_from_name_t)(void* klass, const char* name);
typedef const char* (*il2cpp_field_get_name_t)(void* field);
typedef int (*il2cpp_field_get_flags_t)(void* field);
typedef void (*il2cpp_field_static_get_value_t)(void* field, void* value);
typedef void (*il2cpp_field_static_set_value_t)(void* field, void* value);
typedef void (*il2cpp_field_get_value_t)(void* obj, void* field, void* value);
typedef void (*il2cpp_field_set_value_t)(void* obj, void* field, void* value);
typedef void* (*il2cpp_runtime_invoke_t)(void* method, void* obj, void** params, void** exc);
typedef void* (*il2cpp_thread_attach_t)(void* domain);
typedef void (*il2cpp_thread_detach_t)(void* thread);
typedef void* (*il2cpp_method_get_param_t)(void* method, uint32_t index);
typedef void* (*il2cpp_method_get_return_type_t)(void* method);
typedef char* (*il2cpp_type_get_name_t)(void* type);
typedef void* (*il2cpp_object_get_class_t)(void* obj);
typedef const char* (*il2cpp_class_get_name_t)(void* klass);
typedef void* (*il2cpp_object_unbox_t)(void* obj);

static il2cpp_domain_get_t              p_domain_get;
static il2cpp_domain_get_assemblies_t   p_domain_get_assemblies;
static il2cpp_assembly_get_image_t      p_assembly_get_image;
static il2cpp_image_get_name_t          p_image_get_name;
static il2cpp_class_from_name_t         p_class_from_name;
static il2cpp_class_get_methods_t       p_class_get_methods;
static il2cpp_class_get_method_from_name_t p_class_get_method;
static il2cpp_method_get_name_t         p_method_get_name;
static il2cpp_method_get_param_count_t  p_method_get_param_count;
static il2cpp_class_get_fields_t        p_class_get_fields;
static il2cpp_class_get_field_from_name_t p_class_get_field;
static il2cpp_field_get_name_t          p_field_get_name;
static il2cpp_field_get_flags_t         p_field_get_flags;
static il2cpp_field_static_get_value_t  p_field_static_get;
static il2cpp_field_static_set_value_t  p_field_static_set;
static il2cpp_field_get_value_t         p_field_get;
static il2cpp_field_set_value_t         p_field_set;
static il2cpp_runtime_invoke_t          p_runtime_invoke;
static il2cpp_thread_attach_t           p_thread_attach;
static il2cpp_thread_detach_t           p_thread_detach;
static il2cpp_method_get_param_t        p_method_get_param;
static il2cpp_method_get_return_type_t  p_method_get_ret;
static il2cpp_type_get_name_t           p_type_get_name;
static il2cpp_object_get_class_t        p_object_get_class;
static il2cpp_class_get_name_t          p_class_get_name;
static il2cpp_object_unbox_t            p_object_unbox;

static int g_inited = 0;
static int g_dumped = 0;

static int ensure_api(void) {
    if (g_inited) return 1;
    void* h = dlopen("libil2cpp.so", RTLD_NOLOAD);
    if (!h) h = dlopen("libil2cpp.so", RTLD_LAZY);
    if (!h) return 0;

#define SYM(var, name) var = (var##_t)dlsym(h, name)
    p_domain_get            = (il2cpp_domain_get_t)dlsym(h, "il2cpp_domain_get");
    p_domain_get_assemblies = (il2cpp_domain_get_assemblies_t)dlsym(h, "il2cpp_domain_get_assemblies");
    p_assembly_get_image    = (il2cpp_assembly_get_image_t)dlsym(h, "il2cpp_assembly_get_image");
    p_image_get_name        = (il2cpp_image_get_name_t)dlsym(h, "il2cpp_image_get_name");
    p_class_from_name       = (il2cpp_class_from_name_t)dlsym(h, "il2cpp_class_from_name");
    p_class_get_methods     = (il2cpp_class_get_methods_t)dlsym(h, "il2cpp_class_get_methods");
    p_class_get_method      = (il2cpp_class_get_method_from_name_t)dlsym(h, "il2cpp_class_get_method_from_name");
    p_method_get_name       = (il2cpp_method_get_name_t)dlsym(h, "il2cpp_method_get_name");
    p_method_get_param_count= (il2cpp_method_get_param_count_t)dlsym(h, "il2cpp_method_get_param_count");
    p_class_get_fields      = (il2cpp_class_get_fields_t)dlsym(h, "il2cpp_class_get_fields");
    p_class_get_field       = (il2cpp_class_get_field_from_name_t)dlsym(h, "il2cpp_class_get_field_from_name");
    p_field_get_name        = (il2cpp_field_get_name_t)dlsym(h, "il2cpp_field_get_name");
    p_field_get_flags       = (il2cpp_field_get_flags_t)dlsym(h, "il2cpp_field_get_flags");
    p_field_static_get      = (il2cpp_field_static_get_value_t)dlsym(h, "il2cpp_field_static_get_value");
    p_field_static_set      = (il2cpp_field_static_set_value_t)dlsym(h, "il2cpp_field_static_set_value");
    p_field_get             = (il2cpp_field_get_value_t)dlsym(h, "il2cpp_field_get_value");
    p_field_set             = (il2cpp_field_set_value_t)dlsym(h, "il2cpp_field_set_value");
    p_runtime_invoke        = (il2cpp_runtime_invoke_t)dlsym(h, "il2cpp_runtime_invoke");
    p_thread_attach         = (il2cpp_thread_attach_t)dlsym(h, "il2cpp_thread_attach");
    p_thread_detach         = (il2cpp_thread_detach_t)dlsym(h, "il2cpp_thread_detach");
    p_method_get_param      = (il2cpp_method_get_param_t)dlsym(h, "il2cpp_method_get_param");
    p_method_get_ret        = (il2cpp_method_get_return_type_t)dlsym(h, "il2cpp_method_get_return_type");
    p_type_get_name         = (il2cpp_type_get_name_t)dlsym(h, "il2cpp_type_get_name");
    p_object_get_class      = (il2cpp_object_get_class_t)dlsym(h, "il2cpp_object_get_class");
    p_class_get_name        = (il2cpp_class_get_name_t)dlsym(h, "il2cpp_class_get_name");
    p_object_unbox          = (il2cpp_object_unbox_t)dlsym(h, "il2cpp_object_unbox");
#undef SYM

    if (!p_domain_get || !p_domain_get_assemblies || !p_assembly_get_image ||
        !p_class_from_name || !p_class_get_method || !p_runtime_invoke || !p_thread_attach) {
        LOGE("Missing core il2cpp_* symbols");
        return 0;
    }
    g_inited = 1;
    LOGI("IL2CPP runtime bridge ready");
    return 1;
}

static void* find_class_any(void* domain, const char* ns, const char* name) {
    size_t n = 0;
    void** asms = p_domain_get_assemblies(domain, &n);
    if (!asms) return NULL;
    for (size_t i = 0; i < n; i++) {
        void* img = p_assembly_get_image(asms[i]);
        if (!img) continue;
        void* cls = p_class_from_name(img, ns ? ns : "", name);
        if (cls) return cls;
    }
    return NULL;
}

static void dump_class_info(const char* tag, void* cls) {
    if (!cls || !p_class_get_methods || !p_method_get_name) return;
    LOGI("=== Class %s (%p) ===", tag, cls);
    void* iter = NULL;
    void* m;
    int cnt = 0;
    while ((m = p_class_get_methods(cls, &iter)) != NULL && cnt < 80) {
        const char* mn = p_method_get_name(m);
        uint32_t pc = p_method_get_param_count ? p_method_get_param_count(m) : 0;
        if (!mn || mn[0] == '.') continue;
        const char* rtype = (p_method_get_ret && p_type_get_name) ? p_type_get_name(p_method_get_ret(m)) : "?";
        const char* p0 = (pc >= 1 && p_method_get_param && p_type_get_name) ? p_type_get_name(p_method_get_param(m, 0)) : "";
        LOGI("  M: %s %s(%s)", rtype ? rtype : "?", mn, p0 ? p0 : "");
        cnt++;
    }
}

static void* get_sroptions_instance(void* domain, void** out_cls) {
    void* cls = find_class_any(domain, "", "SROptions");
    if (out_cls) *out_cls = cls;
    if (!cls) return NULL;
    if (!g_dumped) {
        g_dumped = 1;
        dump_class_info("SROptions", cls);
        void* cm = find_class_any(domain, "", "CheatManager");
        if (cm) dump_class_info("CheatManager", cm);
    }
    void* getCur = p_class_get_method(cls, "get_Current", 0);
    if (!getCur) return NULL;
    void* exc = NULL;
    void* inst = p_runtime_invoke(getCur, NULL, NULL, &exc);
    if (exc) {
        LOGE("SROptions.get_Current threw exc=%p", exc);
        return NULL;
    }
    return inst;
}

static int invoke_sropt_bool(void* domain, const char* setter, bool val) {
    void* cls = NULL;
    void* inst = get_sroptions_instance(domain, &cls);
    if (!cls || !inst) return 0;
    void* m = p_class_get_method(cls, setter, 1);
    if (!m) { LOGE("Method %s(1) not found on SROptions", setter); return 0; }
    void* args[1] = { &val };
    void* exc = NULL;
    p_runtime_invoke(m, inst, args, &exc);
    LOGI("SROptions.%s(%d) exc=%p", setter, (int)val, exc);
    return exc == NULL;
}

static int invoke_sropt_int(void* domain, const char* setter, int32_t val) {
    void* cls = NULL;
    void* inst = get_sroptions_instance(domain, &cls);
    if (!cls || !inst) return 0;
    void* m = p_class_get_method(cls, setter, 1);
    if (!m) { LOGE("Method %s(1) not found on SROptions", setter); return 0; }
    void* args[1] = { &val };
    void* exc = NULL;
    p_runtime_invoke(m, inst, args, &exc);
    LOGI("SROptions.%s(%d) exc=%p", setter, val, exc);
    return exc == NULL;
}

static int invoke_sropt_float(void* domain, const char* setter, float val) {
    void* cls = NULL;
    void* inst = get_sroptions_instance(domain, &cls);
    if (!cls || !inst) return 0;
    void* m = p_class_get_method(cls, setter, 1);
    if (!m) { LOGE("Method %s(1) not found on SROptions", setter); return 0; }
    void* args[1] = { &val };
    void* exc = NULL;
    p_runtime_invoke(m, inst, args, &exc);
    LOGI("SROptions.%s(%.2f) exc=%p", setter, val, exc);
    return exc == NULL;
}

static int invoke_sropt_void(void* domain, const char* methodName) {
    void* cls = NULL;
    void* inst = get_sroptions_instance(domain, &cls);
    if (!cls || !inst) return 0;
    void* m = p_class_get_method(cls, methodName, 0);
    if (!m) { LOGE("Method %s(0) not found on SROptions", methodName); return 0; }
    void* exc = NULL;
    p_runtime_invoke(m, inst, NULL, &exc);
    LOGI("SROptions.%s() exc=%p", methodName, exc);
    return exc == NULL;
}

static int set_unity_timescale(void* domain, float scale) {
    void* tcls = find_class_any(domain, "UnityEngine", "Time");
    if (!tcls) return 0;
    void* m = p_class_get_method(tcls, "set_timeScale", 1);
    if (!m) return 0;
    void* args[1] = { &scale };
    void* exc = NULL;
    p_runtime_invoke(m, NULL, args, &exc);
    LOGI("UnityEngine.Time.set_timeScale(%.2f) exc=%p", scale, exc);
    return exc == NULL;
}

static int32_t get_sropt_int(void* domain, const char* getter, int32_t fallback) {
    void* cls = NULL;
    void* inst = get_sroptions_instance(domain, &cls);
    if (!cls || !inst || !p_object_unbox) return fallback;
    void* m = p_class_get_method(cls, getter, 0);
    if (!m) return fallback;
    void* exc = NULL;
    void* boxed = p_runtime_invoke(m, inst, NULL, &exc);
    if (!boxed || exc) return fallback;
    return *(int32_t*)p_object_unbox(boxed);
}

static bool get_sropt_bool(void* domain, const char* getter) {
    void* cls = NULL;
    void* inst = get_sroptions_instance(domain, &cls);
    if (!cls || !inst || !p_object_unbox) return false;
    void* m = p_class_get_method(cls, getter, 0);
    if (!m) return false;
    void* exc = NULL;
    void* boxed = p_runtime_invoke(m, inst, NULL, &exc);
    if (!boxed || exc) return false;
    return (*(uint8_t*)p_object_unbox(boxed)) != 0;
}

static float get_sropt_float(void* domain, const char* getter, float fallback) {
    void* cls = NULL;
    void* inst = get_sroptions_instance(domain, &cls);
    if (!cls || !inst || !p_object_unbox) return fallback;
    void* m = p_class_get_method(cls, getter, 0);
    if (!m) return fallback;
    void* exc = NULL;
    void* boxed = p_runtime_invoke(m, inst, NULL, &exc);
    if (!boxed || exc) return fallback;
    return *(float*)p_object_unbox(boxed);
}

JNIEXPORT jintArray JNICALL
Java_local_bdb_BdbOverlay_nativeQueryState(JNIEnv* env, jclass cls) {
    (void)cls;
    jint out[5] = { 0, 0, 0, 0, 100 }; /* [money, currency, infHealth, infBomb, speedPct] */
    if (ensure_api()) {
        void* domain = p_domain_get();
        if (domain) {
            void* thr = p_thread_attach(domain);
            out[0] = get_sropt_int(domain, "get_Cheat_Money", 0);
            out[1] = get_sropt_int(domain, "get_Cheat_Currency", 0);
            out[2] = get_sropt_bool(domain, "get_Cheat_InfiniteHealth") ? 1 : 0;
            out[3] = get_sropt_bool(domain, "get_Cheat_InfiniteBomb") ? 1 : 0;
            float sp = get_sropt_float(domain, "get_Cheat_GameSpeed", 1.0f);
            out[4] = (jint)(sp * 100.0f + 0.5f);
            if (thr && p_thread_detach) p_thread_detach(thr);
        }
    }
    jintArray arr = (*env)->NewIntArray(env, 5);
    if (arr) (*env)->SetIntArrayRegion(env, arr, 0, 5, out);
    return arr;
}

JNIEXPORT jboolean JNICALL
Java_local_bdb_BdbOverlay_nativeAction(JNIEnv* env, jclass cls, jstring jact, jint arg) {
    (void)cls;
    if (!jact || !ensure_api()) return JNI_FALSE;
    void* domain = p_domain_get();
    if (!domain) return JNI_FALSE;

    const char* act = (*env)->GetStringUTFChars(env, jact, NULL);
    if (!act) return JNI_FALSE;

    void* thr = p_thread_attach(domain);
    int ok = 0;

    if (strcmp(act, "probe") == 0) {
        void* sc = NULL;
        void* inst = get_sroptions_instance(domain, &sc);
        ok = (inst != NULL);
    } else if (strcmp(act, "money") == 0) {
        int32_t cur = get_sropt_int(domain, "get_Cheat_Money", 0);
        int32_t delta = (arg > 0) ? arg : 10000;
        ok = invoke_sropt_int(domain, "set_Cheat_Money", cur + delta);
    } else if (strcmp(act, "currency") == 0) {
        int32_t cur = get_sropt_int(domain, "get_Cheat_Currency", 0);
        int32_t delta = (arg > 0) ? arg : 5000;
        ok = invoke_sropt_int(domain, "set_Cheat_Currency", cur + delta);
    } else if (strcmp(act, "inf_health") == 0) {
        ok = invoke_sropt_bool(domain, "set_Cheat_InfiniteHealth", arg != 0);
    } else if (strcmp(act, "inf_bomb") == 0) {
        ok = invoke_sropt_bool(domain, "set_Cheat_InfiniteBomb", arg != 0);
    } else if (strcmp(act, "replenish_hp") == 0) {
        ok = invoke_sropt_void(domain, "Health_ReplenishHealth");
    } else if (strcmp(act, "add_bomb") == 0) {
        ok = invoke_sropt_void(domain, "AddBomb");
    } else if (strcmp(act, "unlock_ships") == 0) {
        ok = invoke_sropt_void(domain, "UnlockAllShips");
        invoke_sropt_void(domain, "DisableAds");
    } else if (strcmp(act, "unlock_levels") == 0) {
        ok = invoke_sropt_void(domain, "BeatAll");
    } else if (strcmp(act, "speed") == 0) {
        if (arg == 100) {
            ok = invoke_sropt_void(domain, "ResetGameSpeed");
            set_unity_timescale(domain, 1.0f);
        } else {
            float sp = (arg == 70) ? 0.7f : 1.5f;
            ok = invoke_sropt_float(domain, "set_Cheat_GameSpeed", sp);
            if (!ok) ok = set_unity_timescale(domain, sp);
        }
    } else if (strcmp(act, "disable_all") == 0) {
        invoke_sropt_bool(domain, "set_Cheat_InfiniteHealth", false);
        invoke_sropt_bool(domain, "set_Cheat_InfiniteBomb", false);
        invoke_sropt_bool(domain, "set_Cheat_Observer", false);
        invoke_sropt_void(domain, "ResetGameSpeed");
        set_unity_timescale(domain, 1.0f);
        ok = 1;
    }

    if (thr && p_thread_detach) p_thread_detach(thr);
    (*env)->ReleaseStringUTFChars(env, jact, act);
    return ok ? JNI_TRUE : JNI_FALSE;
}
