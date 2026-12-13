package local.xcom;

import android.app.Activity;
import android.app.Dialog;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

/** Scene-aware, edge-snapping XCOM-styled DEV pill attached to UE3JavaApp's DecorView.
 *  Hidden on main menu/loading; shows ONLY Base tools in base and ONLY Tactical tools in battle. */
final class DebugOverlay {
    private static boolean libLoaded;
    private static boolean libAttempted;

    private static native int nativeGetScene();
    private static native boolean nativeExec(String cmd);
    private static native void nativeSetPostFxMode(int mode);
    private static native int nativeGetPostFxMode();
    private static native void nativeNotifyTouch();
    private static native void nativeSetTargetFps(int fps);

    static void applyPostFxMode(int mode) {
        if (ensureLib()) nativeSetPostFxMode(mode);
    }

    static void notifyTouch() {
        if (libLoaded) nativeNotifyTouch();
    }

    static void setTargetFps(int fps) {
        if (ensureLib()) nativeSetTargetFps(fps);
    }

    private static boolean ensureLib() {
        if (!libAttempted) {
            libAttempted = true;
            try {
                System.loadLibrary("xcomdebug");
                libLoaded = true;
            } catch (Throwable t) {
                Log.e("XcomDebug", "Could not load libxcomdebug", t);
            }
        }
        return libLoaded;
    }

    private final Activity host;
    private final boolean zh;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private LinearLayout dockBar;
    private XComUi.HudBadge edgeTab;
    private Dialog panel;
    private int currentScene; // 0 = menu/loading (hidden), 1 = base, 2 = tactical
    private boolean movieHidden;
    private boolean snappedRight;
    private float edgeYFrac = 0.28f;
    private boolean attached;
    // Persistent toggle states (reset when app restarts)
    private boolean stSpeed2x, stAmmo, stItems, stFow, stGod, stNoTarget, stPowerUp;

    private final Runnable pollScene = new Runnable() {
        @Override public void run() {
            if (!attached || host.isFinishing() || host.isDestroyed()) return;
            if (ensureLib()) {
                int s = nativeGetScene();
                boolean movie = GameApp.isMoviePlaying(host);
                if (s != currentScene || movie != movieHidden) {
                    currentScene = s;
                    movieHidden = movie;
                    updateDockVisibility();
                } else if (currentScene != 0 && !movieHidden && dockBar != null) {
                    if (dockBar.getVisibility() != View.VISIBLE) dockBar.setVisibility(View.VISIBLE);
                    dockBar.bringToFront();
                }
            }
            ui.postDelayed(this, 250);
        }
    };

    DebugOverlay(Activity host, boolean zh) {
        this.host = host;
        this.zh = zh;
        android.content.SharedPreferences sp = host.getSharedPreferences("local_xcom", 0);
        snappedRight = sp.getBoolean("dev_edge_right", false);
        edgeYFrac = sp.getFloat("dev_edge_y", 0.28f);
    }

    private int dp(float n) { return XComUi.dp(host, n); }

    private void applyEdgePosition() {
        if (dockBar == null) return;
        ViewGroup decor = (ViewGroup) host.getWindow().getDecorView();
        int H = decor.getHeight();
        FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) dockBar.getLayoutParams();
        if (lp == null) return;
        int gravity = Gravity.TOP | (snappedRight ? Gravity.END : Gravity.START);
        int top = H > 0 ? Math.max(dp(24), Math.min(H - dp(76), Math.round(H * edgeYFrac))) : dp(90);
        if (lp.gravity != gravity || lp.topMargin != top || lp.leftMargin != 0 || lp.rightMargin != 0) {
            lp.gravity = gravity;
            lp.leftMargin = 0;
            lp.rightMargin = 0;
            lp.topMargin = top;
            dockBar.setLayoutParams(lp);
        }
    }

    private void syncEdgeTab() {
        boolean fast = stSpeed2x && currentScene == 2;
        if (edgeTab != null) {
            edgeTab.setText(snappedRight ? "‹" : "›");
            edgeTab.setActive(fast);
        }
        if (dockBar != null) {
            dockBar.setAlpha(fast ? 0.82f : 0.56f);
        }
    }

    private void updateDockVisibility() {
        if (dockBar == null) return;
        if (currentScene == 0 || movieHidden) {
            dockBar.setVisibility(View.GONE);
            if (panel != null && panel.isShowing()) panel.dismiss();
        } else {
            applyEdgePosition();
            dockBar.setVisibility(View.VISIBLE);
            dockBar.bringToFront();
            syncEdgeTab();
        }
    }

    void attach() {
        attached = true;
        if (dockBar == null) {
            ViewGroup decor = (ViewGroup) host.getWindow().getDecorView();
            // Single-tap edge-snapping XCOM tactical handle:
            //   - Subtle 20x46dp translucent tab snapped to left/right edge
            //   - Single tap opens Base/Tactical Debug dialog directly (no two-stage expand)
            //   - Drag vertically or across screen to snap cleanly to left or right edge (persisted)
            dockBar = new LinearLayout(host);
            dockBar.setOrientation(LinearLayout.HORIZONTAL);
            dockBar.setGravity(Gravity.CENTER_VERTICAL);
            dockBar.setElevation(dp(24));
            dockBar.setVisibility(View.GONE);

            edgeTab = new XComUi.HudBadge(host, "›");
            edgeTab.setPadding(0, 0, 0, 0);
            edgeTab.setOnTouchListener(new View.OnTouchListener() {
                float downRawX, downRawY, startTop;
                boolean moved;
                @Override public boolean onTouch(View v, MotionEvent ev) {
                    int H = decor.getHeight(), W = decor.getWidth();
                    if (H <= 0 || W <= 0) return false;
                    FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) dockBar.getLayoutParams();
                    switch (ev.getActionMasked()) {
                        case MotionEvent.ACTION_DOWN:
                            downRawX = ev.getRawX();
                            downRawY = ev.getRawY();
                            startTop = lp.topMargin;
                            moved = false;
                            v.setPressed(true);
                            return true;
                        case MotionEvent.ACTION_MOVE:
                            float dx = ev.getRawX() - downRawX;
                            float dy = ev.getRawY() - downRawY;
                            if (!moved && (Math.abs(dx) > dp(6) || Math.abs(dy) > dp(6))) moved = true;
                            if (moved) {
                                int nt = Math.max(dp(24), Math.min(H - dp(76), Math.round(startTop + dy)));
                                lp.topMargin = nt;
                                dockBar.setLayoutParams(lp);
                                edgeYFrac = (float) nt / H;
                            }
                            return true;
                        case MotionEvent.ACTION_UP:
                        case MotionEvent.ACTION_CANCEL:
                            v.setPressed(false);
                            if (moved) {
                                snappedRight = ev.getRawX() > W * 0.5f;
                                host.getSharedPreferences("local_xcom", 0).edit()
                                        .putBoolean("dev_edge_right", snappedRight)
                                        .putFloat("dev_edge_y", edgeYFrac).apply();
                                applyEdgePosition();
                                syncEdgeTab();
                            } else {
                                openPanel();
                            }
                            return true;
                    }
                    return false;
                }
            });
            dockBar.addView(edgeTab, new LinearLayout.LayoutParams(dp(20), dp(46)));

            FrameLayout.LayoutParams barLp = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.START);
            barLp.topMargin = dp(90);
            decor.addView(dockBar, barLp);
            applyEdgePosition();
            syncEdgeTab();
        }
        dockBar.bringToFront();
        updateDockVisibility();
        ui.removeCallbacks(pollScene);
        ui.post(pollScene);
    }

    private static boolean viewContains(View v, float rawX, float rawY) {
        if (v == null || v.getVisibility() != View.VISIBLE) return false;
        int[] loc = new int[2];
        v.getLocationOnScreen(loc);
        return rawX >= loc[0] && rawX <= loc[0] + v.getWidth()
                && rawY >= loc[1] && rawY <= loc[1] + v.getHeight();
    }

    boolean hitsPill(float rawX, float rawY) {
        return viewContains(dockBar, rawX, rawY);
    }

    void detach() {
        attached = false;
        ui.removeCallbacks(pollScene);
        if (panel != null && panel.isShowing()) panel.dismiss();
        if (dockBar != null) {
            ViewGroup parent = (ViewGroup) dockBar.getParent();
            if (parent != null) parent.removeView(dockBar);
            dockBar = null;
        }
    }

    private void runCmd(String label, String... cmds) {
        if (!ensureLib()) {
            Toast.makeText(host, zh ? "调试桥接未就绪" : "Debug bridge unavailable", Toast.LENGTH_SHORT).show();
            return;
        }
        boolean ok = true;
        for (String c : cmds) ok &= nativeExec(c);
        Toast.makeText(host, (ok ? "✓ " : "✗ ") + label, Toast.LENGTH_SHORT).show();
    }

    private XComUi.Key cmdBtn(String title, Runnable action) {
        XComUi.Key k = new XComUi.Key(host, title);
        k.setOnClickListener(v -> action.run());
        return k;
    }

    private XComUi.Key toggleBtn(String baseTitle, boolean initialOn, java.util.function.Consumer<Boolean> onToggle) {
        final boolean[] state = { initialOn };
        XComUi.Key k = new XComUi.Key(host, baseTitle + (initialOn ? (zh ? "：开" : ": ON") : (zh ? "：关" : ": OFF")));
        k.setActive(initialOn);
        k.setOnClickListener(v -> {
            state[0] = !state[0];
            k.setActive(state[0]);
            k.setText(baseTitle + (state[0] ? (zh ? "：开" : ": ON") : (zh ? "：关" : ": OFF")));
            onToggle.accept(state[0]);
        });
        return k;
    }

    private LinearLayout row3(XComUi.Key a, XComUi.Key b, XComUi.Key c) {
        LinearLayout r = new LinearLayout(host);
        r.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(35), 1f);
        lp.setMargins(dp(3), dp(3), dp(3), dp(3));
        r.addView(a != null ? a : new View(host), lp);
        r.addView(b != null ? b : new View(host), lp);
        r.addView(c != null ? c : new View(host), lp);
        return r;
    }

    private TextView header(String text) {
        TextView t = XComUi.label(host, text, 11.5f, XComUi.TEXT_LABEL, false);
        t.setPadding(dp(4), dp(4), dp(4), dp(1));
        return t;
    }

    private void populateForScene(LinearLayout content, int scene) {
        content.removeAllViews();
        if (scene == 1) {
            content.addView(header(zh ? "资源补给" : "Resources"));
            content.addView(row3(
                    cmdBtn(zh ? "资金 +500" : "Cash +500", () -> runCmd("+500", "GiveCash 500")),
                    cmdBtn(zh ? "融合剂 +50" : "Meld +50", () -> runCmd("Meld +50", "GiveResource Meld 50")),
                    cmdBtn(zh ? "合金 +50" : "Alloys +50", () -> runCmd("Alloys +50", "GiveResource Alloys 50"))
            ));
            content.addView(row3(
                    cmdBtn(zh ? "超铀 +50" : "Elerium +50", () -> runCmd("Elerium +50", "GiveResource Elerium 50")),
                    cmdBtn(zh ? "工程师 +5" : "Engineers +5", () -> runCmd("Engineers +5", "GiveResource Engineers 5")),
                    cmdBtn(zh ? "科学家 +5" : "Scientists +5", () -> runCmd("Scientists +5", "GiveResource Scientists 5"))
            ));
            content.addView(header(zh ? "战略加速" : "Strategy Boost"));
            content.addView(row3(
                    cmdBtn(zh ? "降低全球恐慌" : "Lower Panic", () -> runCmd(zh ? "降低恐慌" : "LowerPanic", "LowerPanic")),
                    cmdBtn(zh ? "兵营全员+1级" : "Level Up +1", () -> runCmd(zh ? "兵营升 1 级" : "LevelUp +1", "LevelUpBarracks 1")),
                    cmdBtn(zh ? "解锁全部科技" : "Give All Tech", () -> runCmd(zh ? "解锁全部科技" : "GiveAllTech", "GiveAllTech"))
            ));
        } else {
            content.addView(header(zh ? "舒心辅助" : "Quality of Life"));
            content.addView(row3(
                    toggleBtn(zh ? "二倍速" : "2x Speed", stSpeed2x, on -> {
                        stSpeed2x = on;
                        syncEdgeTab();
                        runCmd(on ? (zh ? "二倍速 2.0×" : "Speed 2.0x") : (zh ? "恢复原速 1.0×" : "Speed 1.0x"),
                                on ? "Slomo 2.0" : "Slomo 1.0");
                    }),
                    cmdBtn(zh ? "全队刷新行动" : "Unlimited Moves", () -> runCmd(zh ? "全队无限/刷新行动" : "UnlimitedMoves", "UnlimitedMoves", "resetactions")),
                    cmdBtn(zh ? "补满医疗/火箭" : "Refill Items", () -> runCmd(
                            zh ? "补满当前队员道具与弹药" : "Refill Items",
                            "SetMediKitCharges 9", "SetRockets 9", "SetShredderRockets 9", "ReloadAmmo"))
            ));
            content.addView(row3(
                    toggleBtn(zh ? "无限弹药" : "Unlim. Ammo", stAmmo, on -> { stAmmo = on; runCmd(zh ? "无限弹药" : "Unlimited Ammo", "ToggleUnlimitedAmmo"); }),
                    toggleBtn(zh ? "全队无限手雷" : "Inf. Grenades", stItems, on -> { stItems = on; runCmd(zh ? "全队无限手雷" : "Infinite Grenades", "InfiniteGrenades true"); }),
                    cmdBtn(zh ? "全员恢复满血" : "Restore All HP", () -> runCmd(zh ? "恢复满血" : "SetAllHP", "SetAllHP"))
            ));
            content.addView(header(zh ? "强力救场" : "Emergency Cheats"));
            content.addView(row3(
                    toggleBtn(zh ? "去除迷雾" : "No FOW", stFow, on -> { stFow = on; runCmd(zh ? "切换战争迷雾" : "Toggle FOW", "ToggleFOW"); }),
                    toggleBtn(zh ? "全队免伤" : "No Damage", stGod, on -> { stGod = on; runCmd(zh ? "免伤开关" : "ToggleInvincibility", "ToggleInvincibility"); }),
                    toggleBtn(zh ? "幽灵隐身" : "Ghost Mode", stNoTarget, on -> { stNoTarget = on; runCmd(zh ? "幽灵隐身" : "ToggleGhostMode", "ToggleGhostMode"); })
            ));
            content.addView(row3(
                    cmdBtn(zh ? "全队免疫恐慌" : "Disable Panic", () -> runCmd(zh ? "免疫恐慌" : "DisablePanic", "DisablePanic")),
                    cmdBtn(zh ? "队员经验+999" : "Give XP", () -> runCmd(zh ? "经验 +999" : "GiveXP", "GiveXP 999")),
                    cmdBtn(zh ? "一键清场" : "Kill Aliens", () -> runCmd(zh ? "一键清场" : "KillAliens", "killaliens"))
            ));
        }
    }

    private void openPanel() {
        if (panel != null && panel.isShowing()) { panel.dismiss(); return; }
        int scene = currentScene;
        if (scene == 0) return;
        panel = new Dialog(host, android.R.style.Theme_DeviceDefault_NoActionBar_Fullscreen);
        Window w = panel.getWindow();
        GameApp.displayWindow(w, false);
        w.setBackgroundDrawableResource(android.R.color.transparent);
        w.setFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE);

        LinearLayout backdrop = new LinearLayout(host);
        backdrop.setGravity(Gravity.CENTER);
        backdrop.setBackgroundColor(XComUi.BG_DIM);
        backdrop.setClickable(true);
        backdrop.setOnClickListener(v -> panel.dismiss());
        if (Build.VERSION.SDK_INT >= 29) backdrop.setForceDarkAllowed(false);

        XComUi.Frame card = new XComUi.Frame(host, 12);
        card.setClickable(true);
        card.setPadding(dp(14), dp(10), dp(14), dp(10));
        int maxW = Math.min(dp(560), host.getWindow().getDecorView().getWidth() - dp(32));
        backdrop.addView(card, new LinearLayout.LayoutParams(maxW, -2));

        LinearLayout topBar = new LinearLayout(host);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        String heading = scene == 1
                ? (zh ? "基地调试" : "BASE DEBUG")
                : (zh ? "战斗调试" : "TACTICAL DEBUG");
        topBar.addView(XComUi.label(host, heading, 16, XComUi.TEXT_MAIN, true),
                new LinearLayout.LayoutParams(0, dp(30), 1f));
        XComUi.Key close = new XComUi.Key(host, zh ? "收起" : "Close");
        close.setOnClickListener(v -> panel.dismiss());
        topBar.addView(close, new LinearLayout.LayoutParams(dp(72), dp(30)));
        card.addView(topBar);

        LinearLayout.LayoutParams divLp = new LinearLayout.LayoutParams(-1, dp(1));
        divLp.topMargin = dp(4);
        divLp.bottomMargin = dp(4);
        card.addView(XComUi.divider(host), divLp);

        LinearLayout content = new LinearLayout(host);
        content.setOrientation(LinearLayout.VERTICAL);
        populateForScene(content, scene);
        card.addView(content, new LinearLayout.LayoutParams(-1, -2));

        panel.setOnDismissListener(d -> {
            if (dockBar != null) {
                dockBar.setVisibility(currentScene == 0 || movieHidden ? View.GONE : View.VISIBLE);
                dockBar.bringToFront();
                syncEdgeTab();
            }
        });
        panel.setContentView(backdrop);
        w.getDecorView().setSystemUiVisibility(0x1706);
        panel.show();
        w.setLayout(-1, -1);
        w.clearFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE);
        GameApp.displayWindow(w, true);
    }
}
