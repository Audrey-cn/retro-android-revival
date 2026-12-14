/* Reusable Unity IL2CPP ARM64 runtime reflection bridge template.
 * Zero hardcoded offsets, zero edits to libil2cpp.so:
 *   1) dlopen("libil2cpp.so", RTLD_NOLOAD) and bind standard il2cpp_* C APIs.
 *   2) Enumerate any class's exact C# method signatures (return type + param0 type)
 *      via il2cpp_method_get_return_type / il2cpp_method_get_param / il2cpp_type_get_name
 *      so you never guess Int32 vs Boolean vs Single!
 *   3) Safely attach/detach calling thread with il2cpp_thread_attach / il2cpp_thread_detach.
 *
 * See games/beat-da-beat/bdbdebug.c for a full production example.
 */
#include <dlfcn.h>
#include <stdint.h>
#include <stddef.h>
#include <android/log.h>

#define REVIVAL_LOGI(...) __android_log_print(ANDROID_LOG_INFO, "Il2CppBridge", __VA_ARGS__)

typedef void* (*fn_domain_get)(void);
typedef void** (*fn_domain_get_assemblies)(void* domain, size_t* size);
typedef void* (*fn_assembly_get_image)(void* assembly);
typedef void* (*fn_class_from_name)(void* image, const char* ns, const char* name);
typedef void* (*fn_class_get_methods)(void* klass, void** iter);
typedef void* (*fn_class_get_method_from_name)(void* klass, const char* name, int args);
typedef const char* (*fn_method_get_name)(void* method);
typedef uint32_t (*fn_method_get_param_count)(void* method);
typedef void* (*fn_method_get_param)(void* method, uint32_t idx);
typedef void* (*fn_method_get_return_type)(void* method);
typedef char* (*fn_type_get_name)(void* type);
typedef void* (*fn_runtime_invoke)(void* method, void* obj, void** params, void** exc);
typedef void* (*fn_thread_attach)(void* domain);
typedef void (*fn_thread_detach)(void* thread);
typedef void* (*fn_object_unbox)(void* obj);

typedef struct {
    fn_domain_get                 domain_get;
    fn_domain_get_assemblies      domain_get_assemblies;
    fn_assembly_get_image         assembly_get_image;
    fn_class_from_name            class_from_name;
    fn_class_get_methods          class_get_methods;
    fn_class_get_method_from_name class_get_method;
    fn_method_get_name            method_get_name;
    fn_method_get_param_count     method_get_param_count;
    fn_method_get_param           method_get_param;
    fn_method_get_return_type     method_get_return_type;
    fn_type_get_name              type_get_name;
    fn_runtime_invoke             runtime_invoke;
    fn_thread_attach              thread_attach;
    fn_thread_detach              thread_detach;
    fn_object_unbox               object_unbox;
} Il2CppApi;

static inline int il2cpp_api_init(Il2CppApi* api) {
    void* h = dlopen("libil2cpp.so", RTLD_NOLOAD);
    if (!h) h = dlopen("libil2cpp.so", RTLD_LAZY);
    if (!h) return 0;
    api->domain_get             = (fn_domain_get)dlsym(h, "il2cpp_domain_get");
    api->domain_get_assemblies  = (fn_domain_get_assemblies)dlsym(h, "il2cpp_domain_get_assemblies");
    api->assembly_get_image     = (fn_assembly_get_image)dlsym(h, "il2cpp_assembly_get_image");
    api->class_from_name        = (fn_class_from_name)dlsym(h, "il2cpp_class_from_name");
    api->class_get_methods      = (fn_class_get_methods)dlsym(h, "il2cpp_class_get_methods");
    api->class_get_method       = (fn_class_get_method_from_name)dlsym(h, "il2cpp_class_get_method_from_name");
    api->method_get_name        = (fn_method_get_name)dlsym(h, "il2cpp_method_get_name");
    api->method_get_param_count = (fn_method_get_param_count)dlsym(h, "il2cpp_method_get_param_count");
    api->method_get_param       = (fn_method_get_param)dlsym(h, "il2cpp_method_get_param");
    api->method_get_return_type = (fn_method_get_return_type)dlsym(h, "il2cpp_method_get_return_type");
    api->type_get_name          = (fn_type_get_name)dlsym(h, "il2cpp_type_get_name");
    api->runtime_invoke         = (fn_runtime_invoke)dlsym(h, "il2cpp_runtime_invoke");
    api->thread_attach          = (fn_thread_attach)dlsym(h, "il2cpp_thread_attach");
    api->thread_detach          = (fn_thread_detach)dlsym(h, "il2cpp_thread_detach");
    api->object_unbox           = (fn_object_unbox)dlsym(h, "il2cpp_object_unbox");
    return api->domain_get && api->domain_get_assemblies && api->class_from_name && api->runtime_invoke;
}

static inline void* il2cpp_find_class(const Il2CppApi* api, void* domain, const char* ns, const char* name) {
    size_t n = 0;
    void** asms = api->domain_get_assemblies(domain, &n);
    if (!asms) return NULL;
    for (size_t i = 0; i < n; i++) {
        void* img = api->assembly_get_image(asms[i]);
        if (!img) continue;
        void* cls = api->class_from_name(img, ns ? ns : "", name);
        if (cls) return cls;
    }
    return NULL;
}

static inline void il2cpp_dump_methods(const Il2CppApi* api, const char* tag, void* cls) {
    if (!cls || !api->class_get_methods) return;
    REVIVAL_LOGI("=== %s (%p) ===", tag, cls);
    void* iter = NULL;
    void* m;
    while ((m = api->class_get_methods(cls, &iter)) != NULL) {
        const char* mn = api->method_get_name(m);
        uint32_t pc = api->method_get_param_count ? api->method_get_param_count(m) : 0;
        const char* rt = (api->method_get_return_type && api->type_get_name)
            ? api->type_get_name(api->method_get_return_type(m)) : "?";
        const char* p0 = (pc >= 1 && api->method_get_param && api->type_get_name)
            ? api->type_get_name(api->method_get_param(m, 0)) : "";
        REVIVAL_LOGI("  %s %s(%s)", rt ? rt : "?", mn ? mn : "?", p0 ? p0 : "");
    }
}
