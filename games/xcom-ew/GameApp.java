package local.xcom;
import android.app.Activity;
import android.graphics.Matrix;
import android.media.MediaPlayer;
import android.os.SystemClock;
import android.app.Application;
import android.os.Build;
import android.os.Bundle;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.SurfaceView;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.util.Log;
import java.io.*;
import java.lang.reflect.Proxy;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.security.MessageDigest;
import java.util.HashMap;
import java.util.Map;
import java.util.Properties;

/** Keep the original pair of OBBs and all saves intact. Both languages use
 * the same regenerable offline UI copy in app-private storage. */
public final class GameApp extends Application implements Application.ActivityLifecycleCallbacks {
    static volatile boolean prepared;
    private static final String PATH = "MainExpansionFilePath";
    private static final String MAIN = "main.17.com.tt2kgames.xcomew.obb";
    private final Properties config = new Properties();
    @Override public void onCreate() {
        super.onCreate();
        registerActivityLifecycleCallbacks(this);
        if (Build.VERSION.SDK_INT>=28 && getProcessName().endsWith(":reload")) return;
        prepareStorage();
        try (InputStream s = getAssets().open("local/config.properties")) {
            config.load(s);
            android.content.SharedPreferences sp=getSharedPreferences("local_xcom", MODE_PRIVATE);
            String lang=sp.getString("language","zh");
            int fps=sanitizeFps(sp.getInt("fps",60));
            File target = activeMain(lang, fps);
            if (target != null) System.setProperty(PATH, target.getAbsolutePath());
        } catch (Exception e) { Log.e("XcomLanguage","Language pack unavailable",e); }
    }

    private void prepareStorage() {
        File root=getExternalFilesDir(null);
        if (root==null) return;
        File game=new File(root,"XCOM-Enemy Within/XComGame");
        for (String name:new String[]{"SaveData","Save"}) {
            File dir=new File(game,name);
            if (!dir.isDirectory() && !dir.mkdirs()) {
                Log.e("XcomStorage","Cannot create "+name);
                continue;
            }
            try {
                File f=File.createTempFile("probe", ".tmp", dir);
                try (FileOutputStream out=new FileOutputStream(f)) {
                    out.write(1);
                    out.getFD().sync();
                } finally { f.delete(); }
                Log.i("XcomStorage","Writable "+name);
            } catch (IOException e) { Log.e("XcomStorage","Storage check "+name,e); }
        }
    }

    static int sanitizeFps(int fps) { return (fps==30 || fps==90) ? fps : 60; }
    boolean isReady(String lang, int fps) { return config.getProperty("revision")!=null && activeMain(lang,sanitizeFps(fps))!=null; }
    boolean isFastSwitchReady() {
        if (config.getProperty("revision")==null) return false;
        File main = new File(getObbDir(), MAIN);
        return (main.length()>=900_000_000L && main.canWrite()) || sameRevisionCache();
    }
    private File localized() { return new File(getNoBackupFilesDir(), "main.zh.obb"); }
    private File activeMain(String lang, int fps) {
        android.content.SharedPreferences sp = getSharedPreferences("local_xcom", MODE_PRIVATE);
        String cur = sp.getString("revision", "");
        String base = config.getProperty("revision", "missing") + "-" + lang + "-" + fps;
        File main = new File(getObbDir(), MAIN);
        if ((base + "-inplace").equals(cur) && main.length() >= 900_000_000L
                && sp.getLong("main_mtime", -1L) == main.lastModified()) return main;
        if (base.equals(cur) && localized().length() >= 900_000_000L) return localized();
        return null;
    }
    private boolean sameRevisionCache() {
        String rev=config.getProperty("revision","missing")+"-";
        return localized().length()>=900_000_000L
                && getSharedPreferences("local_xcom", MODE_PRIVATE).getString("revision","").startsWith(rev);
    }
    private static Map<String, long[]> readObbIndex(File file) throws IOException {
        Map<String, long[]> map = new HashMap<>();
        try (RandomAccessFile f = new RandomAccessFile(file, "r")) {
            byte[] magic = new byte[11];
            f.readFully(magic);
            if (!"XComOBB".equals(new String(magic, 0, 7, "ASCII"))) throw new IOException("Bad OBB magic");
            int count = ByteBuffer.wrap(magic, 7, 4).order(ByteOrder.LITTLE_ENDIAN).getInt();
            byte[] i4 = new byte[4];
            byte[] i12 = new byte[12];
            for (int i = 0; i < count; i++) {
                f.readFully(i4);
                int nl = ByteBuffer.wrap(i4).order(ByteOrder.LITTLE_ENDIAN).getInt();
                if (nl <= 0 || nl > 2048) throw new IOException("Bad OBB entry length");
                byte[] nb = new byte[nl];
                f.readFully(nb);
                String name = new String(nb, 0, nl - 1, "UTF-8");
                f.readFully(i12);
                ByteBuffer bb = ByteBuffer.wrap(i12).order(ByteOrder.LITTLE_ENDIAN);
                long off = bb.getLong();
                long sz = bb.getInt() & 0xffffffffL;
                map.put(name, new long[]{off, sz});
            }
        }
        return map;
    }
    private static String hex(byte[] data) {
        StringBuilder text = new StringBuilder();
        for (byte b:data) text.append(String.format(java.util.Locale.US,"%02x",b & 255));
        return text.toString();
    }
    private void apply(File file, String part, Map<String, long[]> idx) throws Exception {
        try (RandomAccessFile out = new RandomAccessFile(file,"rw");
             InputStream src = getAssets().open("local/"+part+".bin")) {
            String entry = config.getProperty(part + ".entry");
            long off;
            long size = Long.parseLong(config.getProperty(part+".size"));
            if (entry != null && idx != null && idx.containsKey(entry)) {
                long[] meta = idx.get(entry);
                off = meta[0];
                if (meta[1] != size) throw new IOException("OBB entry size mismatch for " + part);
            } else {
                off = Long.parseLong(config.getProperty(part+".offset"));
            }
            if(off<0 || off+size>out.length()) throw new IOException("Invalid overlay");
            out.seek(off);
            MessageDigest sha = MessageDigest.getInstance("SHA-256");
            byte[] buf = new byte[262144];
            int n;
            while ((n=src.read(buf))!=-1) {
                if (n>size) throw new IOException("Invalid overlay size");
                sha.update(buf,0,n);
                out.write(buf,0,n);
                size-=n;
            }
            if (size!=0 || !hex(sha.digest()).equals(config.getProperty(part+".sha")))
                throw new IOException("Incomplete language assets");
            out.getFD().sync();
        }
    }

    synchronized void prepare(String lang, int rawFps) throws Exception {
        int fps=sanitizeFps(rawFps);
        File main = new File(getObbDir(),MAIN);
        File patch = new File(getObbDir(),"patch.17.com.tt2kgames.xcomew.obb");
        if (main.length()<900_000_000L || patch.length()<500_000_000L)
            throw new FileNotFoundException("Expected both OBBs from 1.7.0");
        if (!"zh".equals(lang) && !"en".equals(lang)) throw new IOException("Invalid locale");
        String stringsPart=("zh".equals(lang)?"strings_":"english_")+fps;
        File ready = activeMain(lang, fps);
        if (ready == null && main.canWrite()) {
            // Patch main.obb in-place (<0.3s) using live XComOBB header offsets and delete legacy 1.48 GB duplicate!
            Map<String, long[]> idx = readObbIndex(main);
            if (!getSharedPreferences("local_xcom", MODE_PRIVATE).edit().remove("revision").commit())
                throw new IOException("Could not invalidate revision");
            for (String part:config.getProperty("both").split(",")) apply(main, part, idx);
            apply(main, stringsPart, idx);
            apply(main, "zh".equals(lang) ? "font" : "latin", idx);
            if (!getSharedPreferences("local_xcom", MODE_PRIVATE).edit()
                    .putString("revision", config.getProperty("revision")+"-"+lang+"-"+fps+"-inplace")
                    .putLong("main_mtime", main.lastModified()).commit())
                throw new IOException("Could not save in-place revision");
            File oldDup = localized();
            if (oldDup.exists() && oldDup.delete()) {
                Log.i("XcomStorage", "Deleted legacy 1.48 GB duplicate main.zh.obb");
            }
            ready = main;
        } else if (ready != null && ready.equals(main)) {
            File oldDup = localized();
            if (oldDup.exists() && oldDup.delete()) {
                Log.i("XcomStorage", "Deleted legacy 1.48 GB duplicate main.zh.obb");
            }
        } else if (ready == null && sameRevisionCache()) {
            Map<String, long[]> idx = readObbIndex(localized());
            if (!getSharedPreferences("local_xcom", MODE_PRIVATE).edit().remove("revision").commit())
                throw new IOException("Could not invalidate revision");
            apply(localized(),stringsPart,idx);
            apply(localized(),"zh".equals(lang)?"font":"latin",idx);
            if (!getSharedPreferences("local_xcom", MODE_PRIVATE).edit()
                    .putString("revision",config.getProperty("revision")+"-"+lang+"-"+fps).commit())
                throw new IOException("Could not update language/fps");
            ready = localized();
        } else if (ready == null) {
            File tmp = File.createTempFile("lang", ".pending", getNoBackupFilesDir());
            try {
                try (FileInputStream in = new FileInputStream(main);
                     FileOutputStream out = new FileOutputStream(tmp)) {
                    byte[] block = new byte[1024*1024];
                    int count;
                    while ((count=in.read(block))!=-1) out.write(block,0,count);
                    out.getFD().sync();
                }
                Map<String, long[]> idx = readObbIndex(tmp);
                for (String part:config.getProperty("both").split(",")) apply(tmp,part,idx);
                apply(tmp,stringsPart,idx);
                apply(tmp,"zh".equals(lang)?"font":"latin",idx);
                if (!getSharedPreferences("local_xcom", MODE_PRIVATE).edit().remove("revision").commit())
                    throw new IOException("Could not invalidate revision");
                if (!tmp.renameTo(localized())) throw new IOException("Could not save translation");
                if (!getSharedPreferences("local_xcom", MODE_PRIVATE).edit()
                        .putString("revision",config.getProperty("revision")+"-"+lang+"-"+fps).commit())
                    throw new IOException("Could not save revision");
                ready = localized();
            } finally { if (tmp.exists()) tmp.delete(); }
        }
        System.setProperty(PATH, ready.getAbsolutePath());
        Log.i("XcomLanguage","Offline "+lang+" "+fps+"fps ready ("+ready.getName()+"): "+config.getProperty("revision"));
    }

    private static void display(Activity a, boolean ready) {
        displayWindow(a.getWindow(),ready);
    }
    static void displayWindow(Window window,boolean ready) {
        if (window==null) return;
        if (Build.VERSION.SDK_INT>=28) {
            WindowManager.LayoutParams lp=window.getAttributes();
            lp.layoutInDisplayCutoutMode=Build.VERSION.SDK_INT>=30 ? 3 : 1;
            window.setAttributes(lp);
        }
        if (!ready) return;
        window.addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN);
        if (Build.VERSION.SDK_INT>=30) {
            window.setDecorFitsSystemWindows(false);
            WindowInsetsController bars=window.getInsetsController();
            if (bars!=null) {
                bars.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                bars.hide(WindowInsets.Type.systemBars());
            }
        } else window.getDecorView().setSystemUiVisibility(0x1706);
    }
    public void onActivityPreCreated(Activity a,Bundle b) {display(a,false);}
    // Stretch-fill movie_view to the full screen, and lock the main GL SurfaceView buffer
    // to exact 16:9 (e.g. 2134x1200 on 2608x1200) so SurfaceFlinger hardware-stretches
    // the entire game edge-to-edge with ZERO black bars and ZERO top/bottom UI cropping.
    private int fixedSurfaceW, fixedSurfaceH;
    private boolean touchScaled;
    static boolean isMoviePlaying(Activity host) {
        if (host == null || host.isFinishing() || host.isDestroyed()) return false;
        try {
            Window w = host.getWindow();
            View root = w != null ? w.getDecorView() : null;
            View anchor = root != null ? root.findViewById(0x7f0d0037) : null;
            if (anchor != null) {
                if (anchor.getVisibility() == View.VISIBLE && anchor.getWidth() > 0 && anchor.getHeight() > 0) {
                    return true;
                }
                if (anchor.getParent() instanceof ViewGroup) {
                    ViewGroup mc = (ViewGroup) anchor.getParent();
                    if (mc.getVisibility() == View.VISIBLE) {
                        for (int i = 0; i < mc.getChildCount(); i++) {
                            View c = mc.getChildAt(i);
                            if (c instanceof SurfaceView && c.getVisibility() == View.VISIBLE
                                    && c.getWidth() > 0 && c.getHeight() > 0) {
                                return true;
                            }
                        }
                    }
                }
            }
            java.lang.reflect.Field f = host.getClass().getDeclaredField("mediaPlayer");
            f.setAccessible(true);
            MediaPlayer mp = (MediaPlayer) f.get(host);
            if (mp != null && mp.isPlaying()) return true;
        } catch (Throwable ignored) {}
        return false;
    }

    private void fitSurfaces(Activity host, View root) {
        View anchor = root.findViewById(0x7f0d0037);  // movie_view in this exact APK
        ViewGroup movieContainer = (anchor != null && anchor.getParent() instanceof ViewGroup)
                ? (ViewGroup) anchor.getParent() : null;
        int dw = root.getWidth(), dh = root.getHeight();
        if (dw > 0 && dh > 0 && dw > Math.round(dh * 16f / 9f) + 4) {
            // Native 16:9 (2132x1200 on 2608x1200) -> silky smooth, zero cropping, hardware stretch-fill!
            int w169 = Math.round(dh * 16f / 9f) & ~1;
            applyFixedGameSurface(root, movieContainer, w169, dh, dw, dh);
            if (!touchScaled && fixedSurfaceW > 0) {
                installTouchScaler(host);
            }
        }
        if (movieContainer == null) return;
        int w = movieContainer.getWidth(), h = movieContainer.getHeight();
        if (w <= 0 || h <= 0) return;
        for (int i=0; i<movieContainer.getChildCount(); ++i) {
            View v = movieContainer.getChildAt(i);
            if (!(v instanceof SurfaceView) || v.getVisibility()!=View.VISIBLE) continue;
            int sw = v.getWidth(), sh = v.getHeight();
            if (sw <= 0 || sh <= 0) continue;
            float sx = (float)w/sw, sy = (float)h/sh;
            float dx = (w-sw)*0.5f - v.getLeft(), dy = (h-sh)*0.5f - v.getTop();
            if (v.getScaleX()==sx && v.getScaleY()==sy
                    && v.getTranslationX()==dx && v.getTranslationY()==dy) continue;
            v.setPivotX(sw*0.5f);
            v.setPivotY(sh*0.5f);
            v.setTranslationX(dx);
            v.setTranslationY(dy);
            v.setScaleX(sx);
            v.setScaleY(sy);
            Log.i("XcomMovie",sw+"x"+sh+" -> "+Math.round(sx*sw)+"x"+Math.round(sy*sh)
                    +" inside "+w+"x"+h);
        }
    }
    private void applyFixedGameSurface(View v, ViewGroup movieContainer, int wSs, int hSs, int dw, int dh) {
        if (v == movieContainer) return;
        if (v instanceof SurfaceView && v.getId() != 0x7f0d0037) {
            SurfaceView sv = (SurfaceView) v;
            if (fixedSurfaceW != wSs || fixedSurfaceH != hSs) {
                fixedSurfaceW = wSs;
                fixedSurfaceH = hSs;
                sv.getHolder().setFixedSize(wSs, hSs);
                Log.i("XcomDisplay", "Locked GL SurfaceView buffer to 16:9 " + wSs + "x" + hSs
                        + " (hardware fill -> " + dw + "x" + dh + ")");
            }
            if (Build.VERSION.SDK_INT >= 30) {
                try {
                    android.view.Surface surf = sv.getHolder().getSurface();
                    if (surf != null && surf.isValid()) {
                        int targetFps = sanitizeFps(getSharedPreferences("local_xcom", MODE_PRIVATE).getInt("fps", 60));
                        surf.setFrameRate((float) targetFps, android.view.Surface.FRAME_RATE_COMPATIBILITY_FIXED_SOURCE);
                    }
                } catch (Throwable ignored) {}
            }
            return;
        }
        if (v instanceof ViewGroup) {
            ViewGroup vg = (ViewGroup) v;
            for (int i = 0; i < vg.getChildCount(); i++) {
                applyFixedGameSurface(vg.getChildAt(i), movieContainer, wSs, hSs, dw, dh);
            }
        }
    }
    private boolean pillGrabbed;
    private void installTouchScaler(Activity host) {
        Window win = host.getWindow();
        if (win == null) return;
        Window.Callback orig = win.getCallback();
        if (orig == null) return;
        touchScaled = true;
        win.setCallback((Window.Callback) Proxy.newProxyInstance(
                Window.Callback.class.getClassLoader(),
                new Class<?>[]{Window.Callback.class},
                (proxy, method, args) -> {
                    if ("dispatchTouchEvent".equals(method.getName()) && args != null && args.length == 1
                            && args[0] instanceof MotionEvent && fixedSurfaceW > 0 && fixedSurfaceH > 0) {
                        DebugOverlay.notifyTouch();
                        MotionEvent ev = (MotionEvent) args[0];
                        int act = ev.getActionMasked();
                        if (act == MotionEvent.ACTION_DOWN) {
                            pillGrabbed = (debugOverlay != null && debugOverlay.hitsPill(ev.getRawX(), ev.getRawY()));
                        }
                        if (!pillGrabbed) {
                            int dw = win.getDecorView().getWidth();
                            int dh = win.getDecorView().getHeight();
                            if (dw > 0 && dh > 0 && (dw != fixedSurfaceW || dh != fixedSurfaceH)) {
                                MotionEvent copy = MotionEvent.obtain(ev);
                                Matrix m = new Matrix();
                                m.setScale((float) fixedSurfaceW / dw, (float) fixedSurfaceH / dh);
                                copy.transform(m);
                                try {
                                    return method.invoke(orig, copy);
                                } finally {
                                    copy.recycle();
                                }
                            }
                        } else if (act == MotionEvent.ACTION_UP || act == MotionEvent.ACTION_CANCEL) {
                            pillGrabbed = false;
                        }
                    }
                    return method.invoke(orig, args);
                }));
    }
    // Only after a language change. UE3 must start its movie state machine.
    // Let the two intro clips finish normally after a seek, retaining its
    // original OnCompletionListener, the looping loading logo and story clips.
    private static void shortenIntro(Activity host) {
        final java.lang.reflect.Field player;
        try {
            player=host.getClass().getDeclaredField("mediaPlayer");
            player.setAccessible(true);
        } catch (ReflectiveOperationException | SecurityException e) {
            Log.w("XcomLanguage","Playing full intro",e);
            return;
        }
        View root=host.getWindow().getDecorView();
        long until=SystemClock.uptimeMillis()+18000;
        root.post(new Runnable(){
            int intro=0;
            @Override public void run() {
                if (host.isFinishing() || host.isDestroyed() || SystemClock.uptimeMillis()>until) return;
                try {
                    MediaPlayer clip=(MediaPlayer)player.get(host);
                    if (clip!=null && clip.isPlaying() && !clip.isLooping()) {
                        int duration=clip.getDuration();
                        // Exact v17 Startup.m4v and IntroTrailer_QT.m4v, in order.
                        if (intro==0 ? duration>=20045 && duration<=20160
                                    : duration>=65240 && duration<=65370) {
                            ++intro;
                            Log.i("XcomLanguage","Advancing startup clip "+intro+" ("+duration+" ms)");
                            clip.setVolume(0f,0f);
                            clip.seekTo(duration-220L, MediaPlayer.SEEK_CLOSEST);
                        }
                    }
                } catch (IllegalAccessException e) {
                    return;
                } catch (IllegalStateException ignored) {
                    // Original app may be between prepare() and playback.
                }
                if (intro<2) root.postDelayed(this,70);
            }
        });
    }

    public void onActivityCreated(Activity a,Bundle b) {
        display(a,false);
        if (a.getClass().getName().equals("com.tt2kgames.xcomew.UE3JavaApp")) {
            fixedSurfaceW = 0; fixedSurfaceH = 0; touchScaled = false;
            View root=a.getWindow().getDecorView();
            // Lock 16:9 GL SurfaceView buffer BEFORE UE3 initializes EGL (avoids mid-render
            // surfaceChanged teardown & SIGSEGV in FES2RenderManager::UpdateAttributesAndProgram
            // on first launch after intro playback!).
            android.util.DisplayMetrics dm = new android.util.DisplayMetrics();
            a.getWindowManager().getDefaultDisplay().getRealMetrics(dm);
            int dw = Math.max(dm.widthPixels, dm.heightPixels);
            int dh = Math.min(dm.widthPixels, dm.heightPixels);
            if (dw > 0 && dh > 0 && dw > Math.round(dh * 16f / 9f) + 4) {
                int w169 = Math.round(dh * 16f / 9f) & ~1;
                View anchor = root.findViewById(0x7f0d0037);
                ViewGroup mc = (anchor != null && anchor.getParent() instanceof ViewGroup)
                        ? (ViewGroup) anchor.getParent() : null;
                applyFixedGameSurface(root, mc, w169, dh, dw, dh);
                installTouchScaler(a);
            }
            root.getViewTreeObserver().addOnGlobalLayoutListener(() -> fitSurfaces(a, root));
            preferHighRefresh(a);
        }
    }
    // Request the display refresh rate matching the user's selected FPS cap (60 / 90 / 120 Hz).
    private void preferHighRefresh(Activity a) {
        if (Build.VERSION.SDK_INT<23) return;
        try {
            int targetFps=sanitizeFps(getSharedPreferences("local_xcom", MODE_PRIVATE).getInt("fps",60));
            android.view.Display d=a.getWindowManager().getDefaultDisplay();
            android.view.Display.Mode cur=d.getMode();
            android.view.Display.Mode best=null;
            float bestDiff=1e9f;
            for (android.view.Display.Mode m:d.getSupportedModes()) {
                if (m.getPhysicalWidth()==cur.getPhysicalWidth() && m.getPhysicalHeight()==cur.getPhysicalHeight()) {
                    float diff=Math.abs(m.getRefreshRate()-targetFps);
                    if (diff<bestDiff) { bestDiff=diff; best=m; }
                }
            }
            if (best!=null) {
                WindowManager.LayoutParams lp=a.getWindow().getAttributes();
                lp.preferredDisplayModeId=best.getModeId();
                lp.preferredRefreshRate=best.getRefreshRate();
                a.getWindow().setAttributes(lp);
                Log.i("XcomDisplay","Preferred mode for "+targetFps+"fps: "+best);
            }
        } catch (RuntimeException e) { Log.w("XcomDisplay","No preferred mode",e); }
    }
    private boolean introShortened;
    private Activity game;
    private Advanced advanced;
    private DebugOverlay debugOverlay;
    private void syncDebugOverlay(Activity a) {
        if (a==null || a.isFinishing() || a.isDestroyed()) return;
        android.content.SharedPreferences sp=getSharedPreferences("local_xcom", MODE_PRIVATE);
        int postFx = sp.getInt("postfx_mode", 2);
        DebugOverlay.applyPostFxMode(postFx);
        DebugOverlay.setTargetFps(sanitizeFps(sp.getInt("fps", 60)));
        boolean on=sp.getBoolean("debug_mode", false);
        boolean zh="zh".equals(sp.getString("language","zh"));
        if (on) {
            if (debugOverlay==null) debugOverlay=new DebugOverlay(a,zh);
            debugOverlay.attach();
        } else if (debugOverlay!=null) {
            debugOverlay.detach();
            debugOverlay=null;
        }
    }
    @Override public Object getSystemService(String name) {
        boolean menu="local.xcom.menu".equals(name);
        if (!menu && !"local.xcom.language".equals(name)) return super.getSystemService(name);
        new android.os.Handler(android.os.Looper.getMainLooper()).post(()->{
            Activity a=game;
            if (a==null || a.isFinishing() || a.isDestroyed() || !a.hasWindowFocus()) return;
            if (advanced!=null && advanced.showing()) return;
            android.content.SharedPreferences sp=getSharedPreferences("local_xcom", MODE_PRIVATE);
            boolean zh="zh".equals(sp.getString("language","zh"));
            int fps=sanitizeFps(sp.getInt("fps",60));
            int postFx=sp.getInt("postfx_mode",2);
            boolean dbg=sp.getBoolean("debug_mode",false);
            advanced=new Advanced(a,zh,fps,postFx,dbg,!menu,()->syncDebugOverlay(a));
            Log.i("XcomLanguage",menu?"Main menu settings dialog":"In-game settings dialog");
            advanced.show();
        });
        return null;
    }
    public void onActivityResumed(Activity a) {
        display(a,true);
        if ("com.tt2kgames.xcomew.UE3JavaApp".equals(a.getClass().getName())) {
            game=a;
            if (!introShortened) {
                introShortened=true;
                if (Build.VERSION.SDK_INT>=28) LaunchFactory.quick=false;
                shortenIntro(a);
            }
            if (advanced!=null && advanced.showing()) {advanced.dismiss();advanced=null;}
            syncDebugOverlay(a);
        }
    }
    public void onActivityStarted(Activity a) {}
    public void onActivityStopped(Activity a) {}
    public void onActivityPaused(Activity a) {if (game==a) game=null;}
    public void onActivityDestroyed(Activity a) {if (debugOverlay!=null && "com.tt2kgames.xcomew.UE3JavaApp".equals(a.getClass().getName())) {debugOverlay.detach();debugOverlay=null;}}
    public void onActivitySaveInstanceState(Activity a,Bundle b) {}
}
