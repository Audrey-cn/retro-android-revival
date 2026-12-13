/* Minimal ARMv7 JNI bridge for in-game UE3 debug console commands & live scene detection.
 * Hooks UXComEngine::Tick on the UE3 game thread to:
 *   1) detect active map via GetMapNameStatic() (0=Menu/Loading, 1=Base/Command1, 2=Tactical)
 *   2) ensure PlayerController->CheatManager (+0x394) exists (constructing XComTacticalCheatManager
 *      or XComStrategyCheatManager if stripped in Shipping builds) and invoke its ProcessConsoleExec
 *      vtable slot (+0x11c) directly! */
#include <jni.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <string.h>
#include <ctype.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <android/log.h>
#include <GLES2/gl2.h>
#include <EGL/egl.h>

#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, "XcomDebug", __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, "XcomDebug", __VA_ARGS__)

typedef struct {
    uint32_t* data;
    int32_t num;
    int32_t max;
} FString;

typedef struct {
    void** data;
    int32_t num;
    int32_t max;
} TArrayPtr;

typedef struct {
    int32_t index;
    int32_t number;
} FName;

typedef void (*TickFn)(void* engine, float dt);
typedef uint32_t (*ExecFn)(void* obj, const uint32_t* cmd, void* ar);
typedef uint32_t (*ConsoleExecFn)(void* obj, const uint32_t* cmd, void* ar, void* executor);
typedef void (*GetMapNameFn)(FString* out);
typedef void (*GetFullNameFn)(FString* out, void* obj, void* stop_outer);
typedef void (*FNameCtorFn)(FName* out, const uint32_t* name, int32_t find_type, uint32_t split_name);
typedef void* (*FindFuncFn)(void* obj, int32_t name_idx, int32_t name_num, uint32_t global);
typedef void (*ProcessEventFn)(void* obj, void* ufunc, void* parms, void* result);
typedef void (*AppFreeFn)(void* ptr);
typedef void* (*GetClassFn)(const uint32_t* pkg);
typedef void* (*StaticFindFn)(void* cls, void* outer, const uint32_t* name, uint32_t exact);
typedef void* (*StaticConstructFn)(void* cls, void* outer, FName name, uint64_t flags, void* tmpl, void* err, void* sub, void* graph);

static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;
static int g_hooked = 0;
static TickFn g_orig_tick = NULL;
static ExecFn g_eng_exec = NULL;
static ExecFn g_lp_exec = NULL;
static GetMapNameFn g_get_map = NULL;
static GetFullNameFn g_get_fullname = NULL;
static FNameCtorFn g_fname_ctor = NULL;
static FindFuncFn g_find_func = NULL;
static ProcessEventFn g_process_event = NULL;
static AppFreeFn g_app_free = NULL;
static GetClassFn g_get_tac_cheat_cls = NULL;
static StaticFindFn g_static_find = NULL;
static StaticConstructFn g_static_construct = NULL;
static void** g_gnull = NULL;
static TArrayPtr* g_objs = NULL;
static void* g_lp_vtable = NULL;

static volatile int g_scene = 0; /* 0 = menu/loading, 1 = base, 2 = tactical */
static volatile int g_postfx = 2; /* 0 = off, 1 = standard filmic, 2 = bright filmic */
static int g_tick_div = 0;
static char g_last_map[64] = "";

/* ---- GLES2 Post-Processing Shader Hook (CAS + Shadow Lift + Filmic Contrast) ---- */
typedef void (*SwapBuffersFn)(void* viewport);
static SwapBuffersFn g_orig_swap = NULL;
static int g_swap_hooked = 0;
static EGLContext g_pp_ctx = EGL_NO_CONTEXT;
static GLuint g_pp_prog = 0;
static GLuint g_pp_vbo = 0;
static GLuint g_pp_tex = 0;
static GLint g_pp_loc_pos = -1;
static GLint g_pp_loc_tex = -1;
static GLint g_pp_loc_texel = -1;
static GLint g_pp_loc_mode = -1;
static int g_pp_w = 0, g_pp_h = 0;

static const char* kPPVert =
    "attribute vec2 aPos;\n"
    "varying vec2 vUv;\n"
    "void main() {\n"
    "  vUv = aPos * 0.5 + 0.5;\n"
    "  gl_Position = vec4(aPos, 0.0, 1.0);\n"
    "}\n";

static const char* kPPFrag =
    "precision mediump float;\n"
    "varying vec2 vUv;\n"
    "uniform sampler2D uTex;\n"
    "uniform vec2 uTexel;\n"
    "uniform float uBright;\n"
    "void main() {\n"
    "  vec3 c = texture2D(uTex, vUv).rgb;\n"
    "  vec3 n = texture2D(uTex, vUv + vec2(0.0, -uTexel.y)).rgb;\n"
    "  vec3 s = texture2D(uTex, vUv + vec2(0.0,  uTexel.y)).rgb;\n"
    "  vec3 e = texture2D(uTex, vUv + vec2( uTexel.x, 0.0)).rgb;\n"
    "  vec3 w = texture2D(uTex, vUv + vec2(-uTexel.x, 0.0)).rgb;\n"
    "  vec3 mn = min(c, min(min(n, s), min(e, w)));\n"
    "  vec3 mx = max(c, max(max(n, s), max(e, w)));\n"
    "  vec3 amp = clamp(min(mn, 1.0 - mx) / max(mx, vec3(0.001)), 0.0, 1.0);\n"
    "  amp = sqrt(amp);\n"
    "  vec3 wt = amp * (-0.16);\n"
    "  vec3 sharp = clamp((c + (n + s + e + w) * wt) / (1.0 + 4.0 * wt), 0.0, 1.0);\n"
    "  float gamma = mix(0.97, 0.88, uBright);\n"
    "  vec3 lifted = pow(max(sharp, vec3(0.0001)), vec3(gamma)) * step(vec3(0.0005), sharp);\n"
    "  vec3 col = lifted + mix(0.020, 0.032, uBright) * (1.0 - lifted) * (1.0 - lifted) * lifted * 4.0;\n"
    "  vec3 filmic = col * col * (3.0 - 2.0 * col);\n"
    "  col = mix(col, filmic, mix(0.20, 0.14, uBright));\n"
    "  float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));\n"
    "  col = clamp(mix(vec3(luma), col, 1.10), 0.0, 1.0);\n"
    "  gl_FragColor = vec4(col, 1.0);\n"
    "}\n";

static GLuint compile_shader(GLenum type, const char* src) {
    GLuint sh = glCreateShader(type);
    if (!sh) return 0;
    glShaderSource(sh, 1, &src, NULL);
    glCompileShader(sh);
    GLint ok = 0;
    glGetShaderiv(sh, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        char buf[256];
        glGetShaderInfoLog(sh, sizeof(buf), NULL, buf);
        LOGE("PostFX shader compile err: %s", buf);
        glDeleteShader(sh);
        return 0;
    }
    return sh;
}

static int ensure_postfx_gl(EGLContext ctx, int w, int h) {
    if (ctx != g_pp_ctx) {
        g_pp_ctx = ctx;
        g_pp_prog = 0; g_pp_vbo = 0; g_pp_tex = 0;
        g_pp_w = 0; g_pp_h = 0;
    }
    if (!g_pp_prog) {
        GLuint vs = compile_shader(GL_VERTEX_SHADER, kPPVert);
        GLuint fs = compile_shader(GL_FRAGMENT_SHADER, kPPFrag);
        if (!vs || !fs) {
            if (vs) glDeleteShader(vs);
            if (fs) glDeleteShader(fs);
            return 0;
        }
        GLuint prog = glCreateProgram();
        glAttachShader(prog, vs);
        glAttachShader(prog, fs);
        glLinkProgram(prog);
        glDeleteShader(vs);
        glDeleteShader(fs);
        GLint ok = 0;
        glGetProgramiv(prog, GL_LINK_STATUS, &ok);
        if (!ok) {
            glDeleteProgram(prog);
            return 0;
        }
        g_pp_prog = prog;
        g_pp_loc_pos = glGetAttribLocation(prog, "aPos");
        g_pp_loc_tex = glGetUniformLocation(prog, "uTex");
        g_pp_loc_texel = glGetUniformLocation(prog, "uTexel");
        g_pp_loc_mode = glGetUniformLocation(prog, "uBright");
        static const GLfloat kQuad[8] = { -1.f, -1.f, 1.f, -1.f, -1.f, 1.f, 1.f, 1.f };
        glGenBuffers(1, &g_pp_vbo);
        glBindBuffer(GL_ARRAY_BUFFER, g_pp_vbo);
        glBufferData(GL_ARRAY_BUFFER, sizeof(kQuad), kQuad, GL_STATIC_DRAW);
        LOGI("PostFX GLES2 CAS+ACES shader ready (prog=%u, %dx%d)", g_pp_prog, w, h);
    }
    if (!g_pp_tex || g_pp_w != w || g_pp_h != h) {
        if (!g_pp_tex) glGenTextures(1, &g_pp_tex);
        glBindTexture(GL_TEXTURE_2D, g_pp_tex);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
        g_pp_w = w; g_pp_h = h;
    }
    return 1;
}

static void run_postfx_pass(void) {
    if (!g_postfx) return;
    EGLDisplay dpy = eglGetCurrentDisplay();
    EGLContext ctx = eglGetCurrentContext();
    EGLSurface surf = eglGetCurrentSurface(EGL_DRAW);
    if (dpy == EGL_NO_DISPLAY || ctx == EGL_NO_CONTEXT || surf == EGL_NO_SURFACE) return;

    GLint fbo = 0;
    glGetIntegerv(GL_FRAMEBUFFER_BINDING, &fbo);
    if (fbo != 0) return;

    EGLint w = 0, h = 0;
    eglQuerySurface(dpy, surf, EGL_WIDTH, &w);
    eglQuerySurface(dpy, surf, EGL_HEIGHT, &h);
    if (w < 320 || h < 240 || w > 4096 || h > 4096) return;

    /* Save minimal GLES2 state touched by this pass */
    GLint prevProg = 0, prevActTex = 0, prevTex2D = 0, prevVbo = 0, prevIbo = 0;
    GLint prevVp[4] = {0, 0, 0, 0};
    GLboolean prevBlend = glIsEnabled(GL_BLEND);
    GLboolean prevDepth = glIsEnabled(GL_DEPTH_TEST);
    GLboolean prevCull = glIsEnabled(GL_CULL_FACE);
    GLboolean prevScissor = glIsEnabled(GL_SCISSOR_TEST);
    GLboolean prevMask[4] = {1, 1, 1, 1};
    glGetIntegerv(GL_CURRENT_PROGRAM, &prevProg);
    glGetIntegerv(GL_ACTIVE_TEXTURE, &prevActTex);
    glActiveTexture(GL_TEXTURE0);
    glGetIntegerv(GL_TEXTURE_BINDING_2D, &prevTex2D);
    glGetIntegerv(GL_ARRAY_BUFFER_BINDING, &prevVbo);
    glGetIntegerv(GL_ELEMENT_ARRAY_BUFFER_BINDING, &prevIbo);
    glGetIntegerv(GL_VIEWPORT, prevVp);
    glGetBooleanv(GL_COLOR_WRITEMASK, prevMask);

    if (ensure_postfx_gl(ctx, w, h) && g_pp_loc_pos >= 0) {
        GLint prevAttrEn = 0, prevAttrSz = 4, prevAttrType = GL_FLOAT, prevAttrNorm = 0, prevAttrStride = 0, prevAttrVbo = 0;
        void* prevAttrPtr = NULL;
        glGetVertexAttribiv(g_pp_loc_pos, GL_VERTEX_ATTRIB_ARRAY_ENABLED, &prevAttrEn);
        glGetVertexAttribiv(g_pp_loc_pos, GL_VERTEX_ATTRIB_ARRAY_SIZE, &prevAttrSz);
        glGetVertexAttribiv(g_pp_loc_pos, GL_VERTEX_ATTRIB_ARRAY_TYPE, &prevAttrType);
        glGetVertexAttribiv(g_pp_loc_pos, GL_VERTEX_ATTRIB_ARRAY_NORMALIZED, &prevAttrNorm);
        glGetVertexAttribiv(g_pp_loc_pos, GL_VERTEX_ATTRIB_ARRAY_STRIDE, &prevAttrStride);
        glGetVertexAttribiv(g_pp_loc_pos, GL_VERTEX_ATTRIB_ARRAY_BUFFER_BINDING, &prevAttrVbo);
        glGetVertexAttribPointerv(g_pp_loc_pos, GL_VERTEX_ATTRIB_ARRAY_POINTER, &prevAttrPtr);

        glBindTexture(GL_TEXTURE_2D, g_pp_tex);
        glCopyTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 0, 0, w, h);

        glDisable(GL_BLEND);
        glDisable(GL_DEPTH_TEST);
        glDisable(GL_CULL_FACE);
        glDisable(GL_SCISSOR_TEST);
        glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        glViewport(0, 0, w, h);

        glUseProgram(g_pp_prog);
        glUniform1i(g_pp_loc_tex, 0);
        glUniform2f(g_pp_loc_texel, 1.0f / (float)w, 1.0f / (float)h);
        if (g_pp_loc_mode >= 0) glUniform1f(g_pp_loc_mode, (g_postfx >= 2) ? 1.0f : 0.0f);
        glBindBuffer(GL_ARRAY_BUFFER, g_pp_vbo);
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, 0);
        glEnableVertexAttribArray(g_pp_loc_pos);
        glVertexAttribPointer(g_pp_loc_pos, 2, GL_FLOAT, GL_FALSE, 0, (const void*)0);
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);

        /* Restore vertex attrib */
        glBindBuffer(GL_ARRAY_BUFFER, prevAttrVbo);
        glVertexAttribPointer(g_pp_loc_pos, prevAttrSz, prevAttrType, prevAttrNorm ? GL_TRUE : GL_FALSE, prevAttrStride, prevAttrPtr);
        if (!prevAttrEn) glDisableVertexAttribArray(g_pp_loc_pos);
    }

    /* Restore GLES2 state */
    glUseProgram(prevProg);
    glBindTexture(GL_TEXTURE_2D, prevTex2D);
    glActiveTexture(prevActTex);
    glBindBuffer(GL_ARRAY_BUFFER, prevVbo);
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, prevIbo);
    glViewport(prevVp[0], prevVp[1], prevVp[2], prevVp[3]);
    glColorMask(prevMask[0], prevMask[1], prevMask[2], prevMask[3]);
    if (prevBlend) glEnable(GL_BLEND); else glDisable(GL_BLEND);
    if (prevDepth) glEnable(GL_DEPTH_TEST); else glDisable(GL_DEPTH_TEST);
    if (prevCull) glEnable(GL_CULL_FACE); else glDisable(GL_CULL_FACE);
    if (prevScissor) glEnable(GL_SCISSOR_TEST); else glDisable(GL_SCISSOR_TEST);
}

static volatile int64_t g_last_touch_ms = 0;
static volatile int g_target_fps = 60;
static int64_t g_last_swap_us = 0;

static int64_t now_us(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000LL + (int64_t)(ts.tv_nsec / 1000);
}

static void hooked_swap_buffers(void* viewport) {
    run_postfx_pass();
    if (g_orig_swap) g_orig_swap(viewport);

    /* Turn-based smart idle throttling: after 4s without touch in Base/Battle,
     * gently pace swaps to 30 FPS (33.3ms); wakes to full 60/90 FPS within 2ms on touch. */
    int64_t t_now = now_us();
    int64_t now_ms = t_now / 1000;
    if (g_last_touch_ms == 0) g_last_touch_ms = now_ms;
    if (g_target_fps > 30 && (g_scene == 1 || g_scene == 2) && (now_ms - g_last_touch_ms >= 4000)) {
        const int64_t target_us = 33333;
        if (g_last_swap_us > 0) {
            int64_t elapsed = t_now - g_last_swap_us;
            int64_t rem = target_us - elapsed;
            while (rem > 1000 && (now_us() / 1000 - g_last_touch_ms >= 4000)) {
                int64_t chunk = rem > 2000 ? 2000 : rem;
                usleep((useconds_t)chunk);
                rem = target_us - (now_us() - g_last_swap_us);
            }
        }
    }
    g_last_swap_us = now_us();
}

#define Q_CAP 32
#define CMD_MAX 128
static uint32_t g_queue[Q_CAP][CMD_MAX];
static int g_head = 0, g_tail = 0;

static void make_utf32(const char* s, uint32_t* out, int cap) {
    int i = 0;
    for (; s[i] && i < cap - 1; i++) out[i] = (uint32_t)(unsigned char)s[i];
    out[i] = 0;
}

static void update_scene(void) {
    if (!g_get_map) return;
    FString s = {NULL, 0, 0};
    g_get_map(&s);
    char ascii[64];
    int n = 0;
    if (s.data && s.num > 1) {
        for (int i = 0; i < s.num - 1 && n < 63; i++) {
            uint32_t ch = s.data[i];
            ascii[n++] = (ch < 128) ? (char)tolower((int)ch) : '_';
        }
    }
    ascii[n] = '\0';
    if (s.data && g_app_free) g_app_free(s.data);

    int next_scene = 0;
    if (n == 0 || strstr(ascii, "xcomshell") || strstr(ascii, "entry")
        || strstr(ascii, "startup") || strstr(ascii, "loadscreen") || strstr(ascii, "cin_")) {
        next_scene = 0;
    } else if (strstr(ascii, "command")) {
        next_scene = 1;
    } else {
        next_scene = 2;
    }
    if (next_scene != g_scene) {
        g_last_touch_ms = now_us() / 1000;
        LOGI("Map='%s' -> scene=%d", ascii, next_scene);
    }
    g_scene = next_scene;
    if (strcmp(ascii, g_last_map) != 0) {
        strncpy(g_last_map, ascii, sizeof(g_last_map) - 1);
        g_last_map[sizeof(g_last_map) - 1] = '\0';
        LOGI("Map='%s' -> scene=%d", g_last_map, next_scene);
    }
}

static void* find_local_player(void) {
    if (!g_objs || !g_objs->data || g_objs->num <= 0 || g_objs->num > 500000 || !g_lp_exec) return NULL;
    if (g_lp_vtable) {
        for (int i = g_objs->num - 1; i >= 0; i--) {
            void* o = g_objs->data[i];
            if (o && *(void**)o == g_lp_vtable && *(void**)((char*)o + 0x40) != NULL) return o;
        }
    }
    for (int i = g_objs->num - 1; i >= 0; i--) {
        void* o = g_objs->data[i];
        if (!o) continue;
        void** vt = *(void***)o;
        if (!vt) continue;
        for (int s = 0; s < 160; s++) {
            if (vt[s] == (void*)g_lp_exec) {
                g_lp_vtable = (void*)vt;
                if (*(void**)((char*)o + 0x40) != NULL) return o;
                break;
            }
        }
    }
    return NULL;
}

static void* ensure_cheat_manager(void* pc) {
    if (!pc) return NULL;
    void** pCM = (void**)((char*)pc + 0x38c);
    if (*pCM) return *pCM;
    if (!g_static_construct || !g_gnull || !*g_gnull) return NULL;

    void* cls = NULL;
    if (g_scene == 1 && g_static_find) {
        uint32_t wname[64];
        make_utf32("XComStrategyGame.XComHeadquartersCheatManager", wname, 64);
        cls = g_static_find(NULL, (void*)(intptr_t)-1, wname, 0);
        if (!cls) {
            make_utf32("XComHeadquartersCheatManager", wname, 64);
            cls = g_static_find(NULL, (void*)(intptr_t)-1, wname, 0);
        }
    }
    if (!cls && g_get_tac_cheat_cls) {
        uint32_t pkg[16];
        make_utf32("XComGame", pkg, 16);
        cls = g_get_tac_cheat_cls(pkg);
    }
    if (!cls) {
        LOGE("CheatManager UClass not found for scene=%d", g_scene);
        return NULL;
    }
    FName none = {0, 0};
    void* cm = g_static_construct(cls, pc, none, 0, NULL, *g_gnull, NULL, NULL);
    if (cm) {
        *pCM = cm;
        LOGI("Constructed CheatManager=%p (cls=%p) on PC=%p", cm, cls, pc);
    }
    return cm;
}

static void obj_fullname(void* obj, char* out, int cap) {
    out[0] = '\0';
    if (!obj || !g_get_fullname) return;
    FString s = {NULL, 0, 0};
    g_get_fullname(&s, obj, NULL);
    int n = 0;
    if (s.data && s.num > 1) {
        for (int i = 0; i < s.num - 1 && n < cap - 1; i++) {
            uint32_t ch = s.data[i];
            out[n++] = (ch >= 32 && ch < 127) ? (char)ch : '?';
        }
    }
    out[n] = '\0';
    if (s.data && g_app_free) g_app_free(s.data);
}

static uint32_t try_console_exec(void* target, const uint32_t* cmd, void* ar, void* pawn, const char* tag) {
    if (!target) return 0;
    void** vt = *(void***)target;
    ConsoleExecFn fn = (ConsoleExecFn)vt[0x11c / 4];
    uint32_t ok = fn(target, cmd, ar, pawn);
    if (ok) {
        LOGI("%s::ProcessConsoleExec(%p) -> 1", tag, target);
        return 1;
    }
    if (g_fname_ctor && g_find_func) {
        uint32_t tok[64];
        int i = 0;
        for (; cmd[i] && cmd[i] != ' ' && i < 63; i++) tok[i] = cmd[i];
        tok[i] = 0;
        FName nm = {0, 0};
        g_fname_ctor(&nm, tok, 0, 1);
        void* ufunc = nm.index ? g_find_func(target, nm.index, nm.number, 0) : NULL;
        uint32_t flags = ufunc ? *(uint32_t*)((char*)ufunc + 0x74) : 0;
        LOGI("%s miss: nm=%d ufunc=%p flags=0x%x", tag, nm.index, ufunc, flags);
        if (ufunc && (flags & 0x200u) == 0) {
            *(uint32_t*)((char*)ufunc + 0x74) = flags | 0x200u;
            ok = fn(target, cmd, ar, pawn);
            LOGI("%s::ProcessConsoleExec(+FUNC_Exec) -> %u", tag, ok);
            return ok;
        }
    } else {
        LOGI("%s::ProcessConsoleExec(%p) -> 0", tag, target);
    }
    return 0;
}

static void refresh_base_hud(void) {
    if (!g_objs || !g_objs->data || !g_fname_ctor || !g_find_func || !g_process_event || !g_get_fullname) return;
    static const char* kFns[] = {
        "ClearResources",
        "UpdateDefaultResources",
        "UpdateData",
        "UpdateHeader",
        "UpdateResources",
        "UpdateHUD"
    };
    enum { K_FN_COUNT = 6 };
    FName fnNames[K_FN_COUNT];
    memset(fnNames, 0, sizeof(fnNames));
    uint32_t wtmp[32];
    for (int f = 0; f < K_FN_COUNT; f++) {
        make_utf32(kFns[f], wtmp, 32);
        g_fname_ctor(&fnNames[f], wtmp, 0, 1);
    }
    int refreshed = 0;
    int n = g_objs->num;
    if (n <= 0 || n > 500000) return;
    for (int i = n - 1; i >= 0 && refreshed < 24; i--) {
        void* o = g_objs->data[i];
        if (!o) continue;
        char name[96];
        int name_ready = 0;
        /* Only touch live UI/HUD instances (skip Default__ CDOs) */
        for (int f = 0; f < K_FN_COUNT; f++) {
            if (!fnNames[f].index) continue;
            void* ufunc = g_find_func(o, fnNames[f].index, fnNames[f].number, 0);
            if (!ufunc) continue;
            uint16_t parms_sz = *(uint16_t*)((char*)ufunc + 126);
            if (parms_sz > 64) continue;
            if (!name_ready) {
                obj_fullname(o, name, sizeof(name));
                name_ready = 1;
                if (strstr(name, "Default__") != NULL) break;
                if (!strstr(name, "UIStrategyHUD") &&
                    !strstr(name, "XGHeadquartersUI") &&
                    !strstr(name, "XGFacilityUI") &&
                    !strstr(name, "XGEngineeringUI") &&
                    !strstr(name, "XGResearchUI") &&
                    !strstr(name, "UISituationRoom") &&
                    !strstr(name, "UIBuildFacilities") &&
                    !strstr(name, "UICyberneticsLab")) {
                    break;
                }
            }
            uint8_t zero_parms[64];
            memset(zero_parms, 0, sizeof(zero_parms));
            g_process_event(o, ufunc, parms_sz ? (void*)zero_parms : NULL, NULL);
            LOGI("Refreshed %s.%s (parms=%u)", name, kFns[f], (unsigned)parms_sz);
            refreshed++;
        }
    }
    if (refreshed > 0) LOGI("Refreshed %d live Base HUD/UI calls immediately", refreshed);
}

static void exec_one(void* engine, const uint32_t* cmd) {
    void* ar = *g_gnull;
    uint32_t ok = 0;

    void* lp = find_local_player();
    void* pc = lp ? *(void**)((char*)lp + 0x40) : NULL;
    char pc_name[96], cm_name[96];
    obj_fullname(pc, pc_name, sizeof(pc_name));
    void* cm = ensure_cheat_manager(pc);
    obj_fullname(cm, cm_name, sizeof(cm_name));
    LOGI("exec_one scene=%d pc=%p(%s) cm=%p(%s)", g_scene, pc, pc_name, cm, cm_name);
    if (pc) {
        void* pawn = *(void**)((char*)pc + 0x1d0);
        void* inp = *(void**)((char*)pc + 0x394);
        if (cm) ok = try_console_exec(cm, cmd, ar, pawn, "CheatManager");
        if (!ok) ok = try_console_exec(pc, cmd, ar, pawn, "PlayerController");
        if (!ok && inp) ok = try_console_exec(inp, cmd, ar, pawn, "PlayerInput");
    }
    if (!ok && g_eng_exec) {
        ok = g_eng_exec(engine, cmd, ar);
        LOGI("UGameEngine::Exec -> %u", ok);
    }
    if (ok && g_scene == 1) {
        refresh_base_hud();
    }
}

static void hooked_tick(void* engine, float dt) {
    if (g_orig_tick) g_orig_tick(engine, dt);

    if ((++g_tick_div % 20) == 0) {
        update_scene();
    }

    if (!g_gnull || !*g_gnull) return;

    for (int burst = 0; burst < 8; burst++) {
        uint32_t cmd[CMD_MAX];
        int has_cmd = 0;
        pthread_mutex_lock(&g_lock);
        if (g_head != g_tail) {
            memcpy(cmd, g_queue[g_head], sizeof(cmd));
            g_head = (g_head + 1) % Q_CAP;
            has_cmd = 1;
        }
        pthread_mutex_unlock(&g_lock);
        if (!has_cmd) break;
        exec_one(engine, cmd);
    }
}

static int install_hook_locked(void) {
    if (g_hooked) return 1;
    void* h = dlopen("libUnrealEngine3.so", RTLD_NOLOAD);
    if (!h) return 0;
    void** pGEngine = (void**)dlsym(h, "GEngine");
    void** pGNull = (void**)dlsym(h, "GNull");
    TickFn targetTick = (TickFn)dlsym(h, "_ZN11UXComEngine4TickEf");
    g_eng_exec = (ExecFn)dlsym(h, "_ZN11UGameEngine4ExecEPKwR13FOutputDevice");
    g_lp_exec = (ExecFn)dlsym(h, "_ZN16UXComLocalPlayer4ExecEPKwR13FOutputDevice");
    if (!g_lp_exec) g_lp_exec = (ExecFn)dlsym(h, "_ZN12ULocalPlayer4ExecEPKwR13FOutputDevice");
    g_get_map = (GetMapNameFn)dlsym(h, "_Z16GetMapNameStaticv");
    g_get_fullname = (GetFullNameFn)dlsym(h, "_ZNK7UObject11GetFullNameEPKS_");
    g_fname_ctor = (FNameCtorFn)dlsym(h, "_ZN5FNameC1EPKw9EFindNamej");
    g_find_func = (FindFuncFn)dlsym(h, "_ZNK7UObject12FindFunctionE5FNamej");
    g_process_event = (ProcessEventFn)dlsym(h, "_ZN7UObject12ProcessEventEP9UFunctionPvS2_");
    g_app_free = (AppFreeFn)dlsym(h, "_Z7appFreePv");
    g_get_tac_cheat_cls = (GetClassFn)dlsym(h, "_ZN25UXComTacticalCheatManager46GetPrivateStaticClassUXComTacticalCheatManagerEPKw");
    g_static_find = (StaticFindFn)dlsym(h, "_ZN7UObject16StaticFindObjectEP6UClassPS_PKwj");
    g_static_construct = (StaticConstructFn)dlsym(h, "_ZN7UObject21StaticConstructObjectEP6UClassPS_5FNameyS2_P13FOutputDeviceS2_P22FObjectInstancingGraph");
    g_objs = (TArrayPtr*)dlsym(h, "_ZN7UObject11GObjObjectsE");
    if (!pGEngine || !*pGEngine || !pGNull || !targetTick) return 0;

    void** vtable = *(void***)(*pGEngine);
    int slot = -1;
    for (int i = 0; i < 256; i++) {
        if (vtable[i] == (void*)targetTick) { slot = i; break; }
    }
    if (slot < 0) return 0;

    uintptr_t addr = (uintptr_t)&vtable[slot];
    uintptr_t page = addr & ~(uintptr_t)(getpagesize() - 1);
    if (mprotect((void*)page, (size_t)getpagesize(), PROT_READ | PROT_WRITE) != 0) return 0;
    g_orig_tick = targetTick;
    g_gnull = pGNull;
    vtable[slot] = (void*)hooked_tick;
    g_hooked = 1;

    /* Hook FES2Core::SwapBuffers GOT slot (base + 0x021d7b74 -> PlatformSwapBuffers) for GLES2 PostFX */
    if (!g_swap_hooked) {
        SwapBuffersFn targetSwap = (SwapBuffersFn)dlsym(h, "_Z19PlatformSwapBuffersP12FES2Viewport");
        Dl_info dli;
        if (targetSwap && dladdr((void*)targetTick, &dli) && dli.dli_fbase) {
            void** gotSlot = (void**)((uintptr_t)dli.dli_fbase + 0x021d7b74u);
            if (*gotSlot == (void*)targetSwap) {
                uintptr_t ga = (uintptr_t)gotSlot;
                uintptr_t gp = ga & ~(uintptr_t)(getpagesize() - 1);
                if (mprotect((void*)gp, (size_t)getpagesize(), PROT_READ | PROT_WRITE) == 0) {
                    g_orig_swap = targetSwap;
                    *gotSlot = (void*)hooked_swap_buffers;
                    g_swap_hooked = 1;
                    LOGI("Hooked PlatformSwapBuffers GOT @ %p for GLES2 CAS+ACES PostFX", gotSlot);
                }
            }
        }
    }
    typedef const uint32_t* (*TexFmtNameFn)(void);
    TexFmtNameFn get_tfmt = (TexFmtNameFn)dlsym(h, "_Z30appGetAndroidTextureFormatNamev");
    char tfmt[32] = "?";
    if (get_tfmt) {
        const uint32_t* w = get_tfmt();
        int k = 0;
        if (w) for (; w[k] && k < 31; k++) tfmt[k] = (w[k] < 128) ? (char)w[k] : '?';
        tfmt[k] = '\0';
    }
    LOGI("Hooked UXComEngine::Tick at vtable[%d] (construct=%p tacCls=%p texFmt=%s)", slot, g_static_construct, g_get_tac_cheat_cls, tfmt);
    return 1;
}

JNIEXPORT jint JNICALL
Java_local_xcom_DebugOverlay_nativeGetScene(JNIEnv* env, jclass cls) {
    (void)env; (void)cls;
    if (!g_hooked) {
        pthread_mutex_lock(&g_lock);
        install_hook_locked();
        pthread_mutex_unlock(&g_lock);
    }
    return g_scene;
}

JNIEXPORT jboolean JNICALL
Java_local_xcom_DebugOverlay_nativeExec(JNIEnv* env, jclass cls, jstring jcmd) {
    (void)cls;
    if (!jcmd) return JNI_FALSE;
    const char* utf = (*env)->GetStringUTFChars(env, jcmd, NULL);
    if (!utf) return JNI_FALSE;

    pthread_mutex_lock(&g_lock);
    int ok = install_hook_locked();
    if (ok) {
        int next = (g_tail + 1) % Q_CAP;
        if (next != g_head) {
            make_utf32(utf, g_queue[g_tail], CMD_MAX);
            g_tail = next;
        } else {
            ok = 0;
        }
    }
    pthread_mutex_unlock(&g_lock);

    LOGI("Queued cmd='%s' ok=%d", utf, ok);
    (*env)->ReleaseStringUTFChars(env, jcmd, utf);
    return ok ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT void JNICALL
Java_local_xcom_DebugOverlay_nativeSetPostFxMode(JNIEnv* env, jclass cls, jint mode) {
    (void)env; (void)cls;
    pthread_mutex_lock(&g_lock);
    install_hook_locked();
    pthread_mutex_unlock(&g_lock);
    g_postfx = (mode >= 0 && mode <= 2) ? mode : 2;
    LOGI("PostFX mode -> %d (0=Off, 1=Standard, 2=Bright)", g_postfx);
}

JNIEXPORT jint JNICALL
Java_local_xcom_DebugOverlay_nativeGetPostFxMode(JNIEnv* env, jclass cls) {
    (void)env; (void)cls;
    return g_postfx;
}

JNIEXPORT void JNICALL
Java_local_xcom_DebugOverlay_nativeNotifyTouch(JNIEnv* env, jclass cls) {
    (void)env; (void)cls;
    g_last_touch_ms = now_us() / 1000;
}

JNIEXPORT void JNICALL
Java_local_xcom_DebugOverlay_nativeSetTargetFps(JNIEnv* env, jclass cls, jint fps) {
    (void)env; (void)cls;
    g_target_fps = (fps >= 30 && fps <= 120) ? fps : 60;
    g_last_touch_ms = now_us() / 1000;
}
