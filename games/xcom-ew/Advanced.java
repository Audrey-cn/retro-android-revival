package local.xcom;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.ResultReceiver;
import android.util.Log;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.lang.reflect.Proxy;

/** Embedded directly inside the Options -> Advanced tab's interior black box.
 *  No separate popup dialog: top tabs (Sound/Gameplay/Advanced) and bottom buttons stay live. */
final class Advanced {
    private final Activity host;
    private final boolean curZh;
    private final int curFps;
    private final int curPostFx;
    private final boolean curDebug;
    private final boolean inGame;
    private final Runnable onDebugChanged;

    private LinearLayout panel;
    private Window.Callback origCallback;
    private boolean switching;

    private boolean nextZh;
    private int nextFps;
    private int nextPostFx;
    private boolean nextDebug;

    Advanced(Activity a, boolean chinese, int fps, int postFxMode, boolean debugMode, boolean inGame, Runnable onDebugChanged) {
        this.host = a;
        this.curZh = chinese;
        this.curFps = GameApp.sanitizeFps(fps);
        this.curPostFx = (postFxMode >= 0 && postFxMode <= 2) ? postFxMode : 2;
        this.curDebug = debugMode;
        this.inGame = inGame;
        this.onDebugChanged = onDebugChanged;
        this.nextZh = curZh;
        this.nextFps = curFps;
        this.nextPostFx = curPostFx;
        this.nextDebug = curDebug;
    }

    boolean showing() { return panel != null || switching; }

    void dismiss() {
        restoreWindowCallback();
        if (panel != null) {
            ViewGroup parent = (ViewGroup) panel.getParent();
            if (parent != null) parent.removeView(panel);
            panel = null;
        }
    }

    private void restoreWindowCallback() {
        if (origCallback != null) {
            Window w = host.getWindow();
            if (w != null) w.setCallback(origCallback);
            origCallback = null;
        }
    }

    private int dp(float n) { return XComUi.dp(host, n); }

    private LinearLayout optionRow(String title, XComUi.Key... buttons) {
        LinearLayout row = new LinearLayout(host);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(2), 0, dp(2));
        TextView lbl = XComUi.label(host, title, 13.5f, XComUi.TEXT_LABEL, false);
        lbl.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        lbl.setPadding(0, 0, dp(12), 0);
        row.addView(lbl, new LinearLayout.LayoutParams(dp(106), dp(29)));
        for (int i = 0; i < buttons.length; i++) {
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(29), 1f);
            lp.leftMargin = i == 0 ? 0 : dp(8);
            row.addView(buttons[i], lp);
        }
        return row;
    }

    void show() {
        if (panel != null) return;
        ViewGroup decor = (ViewGroup) host.getWindow().getDecorView();
        int W = decor.getWidth(), H = decor.getHeight();
        if (W <= 0 || H <= 0) return;

        // Exact measured interior of OptionsPCScreen's Advanced tab black box
        int boxLeft = Math.round(W * 0.216f);
        int boxTop = Math.round(H * 0.278f);
        int boxW = Math.round(W * 0.580f);
        int boxH = Math.round(H * 0.456f);

        panel = new LinearLayout(host);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setGravity(Gravity.CENTER_VERTICAL);
        panel.setBackgroundColor(Color.BLACK);
        panel.setPadding(dp(24), dp(4), dp(28), dp(4));
        if (Build.VERSION.SDK_INT >= 29) panel.setForceDarkAllowed(false);

        // Inline apply row (only enabled/highlighted when Language or FPS changed)
        XComUi.Key applyBtn = new XComUi.Key(host, curZh ? "应用并重载" : "Apply & Reload");
        applyBtn.setAccent(true);
        TextView note = XComUi.label(host, "", 11.5f, 0xff8bb5be, false);

        Runnable syncFooter = () -> {
            boolean dirty = (nextZh != curZh || nextFps != curFps);
            applyBtn.setVisibility(dirty ? View.VISIBLE : View.INVISIBLE);
            if (dirty) {
                note.setTextColor(inGame ? XComUi.TEXT_WARN : XComUi.TEXT_LABEL);
                note.setText(inGame
                        ? (curZh ? "重载将返回主菜单，未保存进度会丢失，请先存档" : "Reloads to main menu; save progress first")
                        : (curZh ? "点击右侧按钮立即应用并重载游戏" : "Tap Apply to reload with new settings"));
            } else {
                note.setTextColor(0xff8bb5be);
                note.setText(curZh ? "画质滤镜与调试模式即时生效；语言与帧率需重载"
                        : "Post-FX & Debug Mode are instant; Language/FPS reload");
            }
        };

        // Row 1: Language
        XComUi.Key bZh = new XComUi.Key(host, "简体中文");
        XComUi.Key bEn = new XComUi.Key(host, "English");
        Runnable syncLang = () -> { bZh.setActive(nextZh); bEn.setActive(!nextZh); syncFooter.run(); };
        bZh.setOnClickListener(v -> { nextZh = true; syncLang.run(); });
        bEn.setOnClickListener(v -> { nextZh = false; syncLang.run(); });
        panel.addView(optionRow(curZh ? "游戏语言：" : "Language:", bZh, bEn));

        // Row 2: FPS Cap (30 / 60 / 90)
        XComUi.Key b30 = new XComUi.Key(host, curZh ? "30 帧 · 省电" : "30 FPS");
        XComUi.Key b60 = new XComUi.Key(host, curZh ? "60 帧 · 推荐" : "60 FPS");
        XComUi.Key b90 = new XComUi.Key(host, curZh ? "90 帧 · 高刷" : "90 FPS");
        Runnable syncFps = () -> { b30.setActive(nextFps == 30); b60.setActive(nextFps == 60); b90.setActive(nextFps == 90); syncFooter.run(); };
        b30.setOnClickListener(v -> { nextFps = 30; syncFps.run(); });
        b60.setOnClickListener(v -> { nextFps = 60; syncFps.run(); });
        b90.setOnClickListener(v -> { nextFps = 90; syncFps.run(); });
        panel.addView(optionRow(curZh ? "帧率上限：" : "Frame Rate:", b30, b60, b90));

        // Row 3: Post-FX Filter (for ALL players, instant — no reload needed!)
        XComUi.Key bFx0 = new XComUi.Key(host, curZh ? "原版" : "Original");
        XComUi.Key bFx1 = new XComUi.Key(host, curZh ? "标准电影" : "Filmic");
        XComUi.Key bFx2 = new XComUi.Key(host, curZh ? "明亮电影" : "Bright");
        Runnable syncFx = () -> { bFx0.setActive(nextPostFx == 0); bFx1.setActive(nextPostFx == 1); bFx2.setActive(nextPostFx == 2); };
        java.util.function.IntConsumer pickFx = mode -> {
            nextPostFx = mode;
            syncFx.run();
            host.getSharedPreferences("local_xcom", 0).edit().putInt("postfx_mode", mode).apply();
            DebugOverlay.applyPostFxMode(mode);
        };
        bFx0.setOnClickListener(v -> pickFx.accept(0));
        bFx1.setOnClickListener(v -> pickFx.accept(1));
        bFx2.setOnClickListener(v -> pickFx.accept(2));
        panel.addView(optionRow(curZh ? "画质滤镜：" : "Post-FX:", bFx0, bFx1, bFx2));

        // Row 4: Debug Mode (instant toggle — no reload needed!)
        XComUi.Key bDbgOff = new XComUi.Key(host, curZh ? "关闭" : "Off");
        XComUi.Key bDbgOn = new XComUi.Key(host, curZh ? "开启（右上角 DEV）" : "On (Top-Right DEV)");
        Runnable syncDbg = () -> { bDbgOff.setActive(!nextDebug); bDbgOn.setActive(nextDebug); };
        bDbgOff.setOnClickListener(v -> {
            nextDebug = false;
            syncDbg.run();
            host.getSharedPreferences("local_xcom", 0).edit().putBoolean("debug_mode", false).apply();
            if (onDebugChanged != null) onDebugChanged.run();
        });
        bDbgOn.setOnClickListener(v -> {
            nextDebug = true;
            syncDbg.run();
            host.getSharedPreferences("local_xcom", 0).edit().putBoolean("debug_mode", true).apply();
            if (onDebugChanged != null) onDebugChanged.run();
        });
        panel.addView(optionRow(curZh ? "调试模式：" : "Debug Mode:", bDbgOff, bDbgOn));

        // Footer row inside the Advanced tab
        LinearLayout footer = new LinearLayout(host);
        footer.setOrientation(LinearLayout.HORIZONTAL);
        footer.setGravity(Gravity.CENTER_VERTICAL);
        footer.setPadding(dp(8), dp(2), 0, 0);
        footer.addView(note, new LinearLayout.LayoutParams(0, -2, 1f));
        LinearLayout.LayoutParams alp = new LinearLayout.LayoutParams(dp(122), dp(28));
        alp.leftMargin = dp(8);
        footer.addView(applyBtn, alp);
        panel.addView(footer);

        applyBtn.setOnClickListener(v -> reload(nextZh ? "zh" : "en", nextFps));
        syncLang.run();
        syncFps.run();
        syncFx.run();
        syncDbg.run();

        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(boxW, boxH, Gravity.TOP | Gravity.START);
        lp.leftMargin = boxLeft;
        lp.topMargin = boxTop;
        decor.addView(panel, lp);

        // Observe outside taps (Sound/Gameplay tabs, Back arrow, Save & Exit, Credits) and Back key:
        // hide our embedded panel immediately while letting the event pass straight through to UE3!
        Window w = host.getWindow();
        origCallback = w.getCallback();
        final Window.Callback base = origCallback;
        final int advTabLeft = Math.round(W * 0.480f), advTabRight = Math.round(W * 0.620f);
        final int advTabTop = Math.round(H * 0.200f), advTabBot = Math.round(H * 0.278f);
        Window.Callback proxy = (Window.Callback) Proxy.newProxyInstance(
                Window.Callback.class.getClassLoader(),
                new Class<?>[]{Window.Callback.class},
                (p, method, args) -> {
                    String name = method.getName();
                    if ("dispatchTouchEvent".equals(name) && args != null && args.length == 1 && args[0] instanceof MotionEvent) {
                        MotionEvent ev = (MotionEvent) args[0];
                        if (ev.getActionMasked() == MotionEvent.ACTION_DOWN && panel != null) {
                            float x = ev.getRawX(), y = ev.getRawY();
                            boolean inBox = x >= boxLeft && x <= boxLeft + boxW && y >= boxTop && y <= boxTop + boxH;
                            boolean onAdvTab = x >= advTabLeft && x <= advTabRight && y >= advTabTop && y <= advTabBot;
                            if (!inBox && !onAdvTab) {
                                dismiss();
                            }
                        }
                    } else if ("dispatchKeyEvent".equals(name) && args != null && args.length == 1 && args[0] instanceof KeyEvent) {
                        KeyEvent ke = (KeyEvent) args[0];
                        if (ke.getKeyCode() == KeyEvent.KEYCODE_BACK && ke.getAction() == KeyEvent.ACTION_DOWN) {
                            dismiss();
                        }
                    }
                    return method.invoke(base, args);
                });
        w.setCallback(proxy);
    }

    void reload(final String nextLang, final int fps) {
        if (switching) return;
        switching = true;
        try {
            Intent jump = new Intent(host, ReloadActivity.class);
            Bundle link = new Bundle();
            link.putBinder("engine", new android.os.Binder());
            jump.putExtras(link);
            jump.putExtra("english", "en".equals(nextLang));
            jump.putExtra("fps", fps);
            jump.putExtra("exit", new ResultReceiver(new Handler(Looper.getMainLooper())) {
                @Override protected void onReceiveResult(int result, Bundle args) {
                    if (result == 1 && switching && !host.isFinishing()) {
                        if (!host.getSharedPreferences("local_xcom", 0).edit()
                                .putString("pending", nextLang)
                                .putInt("pending_fps", fps)
                                .commit()) {
                            Log.e("XcomLanguage", "Preferences not writable");
                            return;
                        }
                        Log.i("XcomLanguage", "Reloading for " + nextLang + " / " + fps + "fps");
                        host.finish();
                    }
                }
            });
            host.startActivity(jump);
            host.overridePendingTransition(0, 0);
            dismiss();
        } catch (RuntimeException e) {
            Log.e("XcomLanguage", "Reload unavailable", e);
            switching = false;
            dismiss();
            Toast.makeText(host, curZh ? "未能重载，设置未改变。" : "Could not reload. Settings unchanged.", Toast.LENGTH_LONG).show();
        }
    }
}
