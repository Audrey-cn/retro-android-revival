package local.bdb;

import android.app.Activity;
import android.app.Dialog;
import android.os.Build;
import android.util.Log;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

/** Single-tap edge-snapping neon debug/cheat overlay for Beat Da Beat (IL2CPP runtime bridge). */
final class BdbOverlay {
    private static boolean libLoaded;
    private static boolean libAttempted;

    private static native boolean nativeAction(String action, int arg);
    private static native int[] nativeQueryState();

    private static boolean ensureLib() {
        if (!libAttempted) {
            libAttempted = true;
            try {
                System.loadLibrary("bdbdebug");
                libLoaded = true;
            } catch (Throwable t) {
                Log.e("BdbDebug", "Could not load libbdbdebug", t);
            }
        }
        return libLoaded;
    }

    private final Activity host;
    private LinearLayout dockBar;
    private BdbUi.EdgeTab edgeTab;
    private Dialog panel;
    private boolean snappedRight;
    private float edgeYFrac = 0.28f;
    private boolean stHealth, stBomb, stSlow, stFast;
    private TextView statusText;

    BdbOverlay(Activity host) {
        this.host = host;
        android.content.SharedPreferences sp = host.getSharedPreferences("local_bdb", 0);
        snappedRight = sp.getBoolean("edge_right", false);
        edgeYFrac = sp.getFloat("edge_y", 0.28f);
    }

    private int dp(float n) { return BdbUi.dp(host, n); }

    private void applyEdgePosition() {
        if (dockBar == null) return;
        ViewGroup decor = (ViewGroup) host.getWindow().getDecorView();
        int H = decor.getHeight();
        FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) dockBar.getLayoutParams();
        if (lp == null) return;
        int gravity = Gravity.TOP | (snappedRight ? Gravity.END : Gravity.START);
        int top = H > 0 ? Math.max(dp(24), Math.min(H - dp(76), Math.round(H * edgeYFrac))) : dp(90);
        lp.gravity = gravity;
        lp.leftMargin = 0;
        lp.rightMargin = 0;
        lp.topMargin = top;
        dockBar.setLayoutParams(lp);
    }

    private void syncEdgeTab() {
        boolean anyActive = stHealth || stBomb || stSlow || stFast;
        if (edgeTab != null) {
            edgeTab.setText(snappedRight ? "‹" : "›");
            edgeTab.setActive(anyActive);
        }
        if (dockBar != null) {
            dockBar.setAlpha(anyActive ? 0.84f : 0.56f);
        }
    }

    private void refreshStateFromGame() {
        if (!ensureLib()) return;
        int[] st = nativeQueryState();
        if (st == null || st.length < 5) return;
        stHealth = st[2] != 0;
        stBomb = st[3] != 0;
        stSlow = st[4] < 90;
        stFast = st[4] > 110;
        if (statusText != null) {
            statusText.setText("金币 " + st[0] + "  ·  货币 " + st[1] + "  ·  速度 " + (st[4] / 100f) + "×");
        }
        syncEdgeTab();
    }

    void attach() {
        if (dockBar == null) {
            ViewGroup decor = (ViewGroup) host.getWindow().getDecorView();
            dockBar = new LinearLayout(host);
            dockBar.setOrientation(LinearLayout.HORIZONTAL);
            dockBar.setGravity(Gravity.CENTER_VERTICAL);
            dockBar.setElevation(dp(24));

            edgeTab = new BdbUi.EdgeTab(host, "›");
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
                                host.getSharedPreferences("local_bdb", 0).edit()
                                        .putBoolean("edge_right", snappedRight)
                                        .putFloat("edge_y", edgeYFrac).apply();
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
            dockBar.addView(edgeTab, new LinearLayout.LayoutParams(dp(22), dp(48)));

            FrameLayout.LayoutParams barLp = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.START);
            barLp.topMargin = dp(90);
            decor.addView(dockBar, barLp);
            decor.post(() -> {
                applyEdgePosition();
                syncEdgeTab();
                dockBar.bringToFront();
            });
        } else {
            dockBar.setVisibility(View.VISIBLE);
            dockBar.bringToFront();
            syncEdgeTab();
        }
    }

    void detach() {
        if (panel != null && panel.isShowing()) panel.dismiss();
        if (dockBar != null) {
            ViewGroup parent = (ViewGroup) dockBar.getParent();
            if (parent != null) parent.removeView(dockBar);
            dockBar = null;
        }
    }

    private void runAct(String label, String act, int arg) {
        if (!ensureLib()) {
            Toast.makeText(host, "调试桥接未就绪", Toast.LENGTH_SHORT).show();
            return;
        }
        boolean ok = nativeAction(act, arg);
        refreshStateFromGame();
        Toast.makeText(host, (ok ? "✓ " : "✗ ") + label, Toast.LENGTH_SHORT).show();
    }

    private BdbUi.Key cmdBtn(String title, Runnable action) {
        BdbUi.Key k = new BdbUi.Key(host, title);
        k.setOnClickListener(v -> action.run());
        return k;
    }

    private BdbUi.Key toggleBtn(String baseTitle, boolean initialOn, java.util.function.Consumer<Boolean> onToggle) {
        final boolean[] state = { initialOn };
        BdbUi.Key k = new BdbUi.Key(host, baseTitle + (initialOn ? "：开" : "：关"));
        k.setActive(initialOn);
        k.setOnClickListener(v -> {
            state[0] = !state[0];
            k.setActive(state[0]);
            k.setText(baseTitle + (state[0] ? "：开" : "：关"));
            onToggle.accept(state[0]);
        });
        return k;
    }

    private LinearLayout row3(BdbUi.Key a, BdbUi.Key b, BdbUi.Key c) {
        LinearLayout r = new LinearLayout(host);
        r.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(36), 1f);
        lp.setMargins(dp(3), dp(3), dp(3), dp(3));
        r.addView(a != null ? a : new View(host), lp);
        r.addView(b != null ? b : new View(host), lp);
        r.addView(c != null ? c : new View(host), lp);
        return r;
    }

    private TextView header(String text) {
        TextView t = BdbUi.label(host, text, 11.5f, BdbUi.TEXT_LABEL, false);
        t.setPadding(dp(4), dp(4), dp(4), dp(1));
        return t;
    }

    private void openPanel() {
        if (panel != null && panel.isShowing()) { panel.dismiss(); return; }
        if (ensureLib()) {
            nativeAction("probe", 0);
            refreshStateFromGame();
        }

        panel = new Dialog(host, android.R.style.Theme_DeviceDefault_NoActionBar_Fullscreen);
        Window w = panel.getWindow();
        BdbApp.displayWindow(w, false);
        w.setBackgroundDrawableResource(android.R.color.transparent);
        w.setFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE);

        LinearLayout backdrop = new LinearLayout(host);
        backdrop.setGravity(Gravity.CENTER);
        backdrop.setBackgroundColor(BdbUi.BG_DIM);
        backdrop.setClickable(true);
        backdrop.setOnClickListener(v -> panel.dismiss());
        if (Build.VERSION.SDK_INT >= 29) backdrop.setForceDarkAllowed(false);

        BdbUi.Frame card = new BdbUi.Frame(host, 12);
        card.setClickable(true);
        card.setPadding(dp(14), dp(10), dp(14), dp(10));
        int maxW = Math.min(dp(560), host.getWindow().getDecorView().getWidth() - dp(32));
        backdrop.addView(card, new LinearLayout.LayoutParams(maxW, -2));

        LinearLayout topBar = new LinearLayout(host);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout titleCol = new LinearLayout(host);
        titleCol.setOrientation(LinearLayout.VERTICAL);
        titleCol.addView(BdbUi.label(host, "Beat Da Beat · 调试面板", 15.5f, BdbUi.TEXT_MAIN, true));
        statusText = BdbUi.label(host, "", 11f, BdbUi.NEON_CYAN, false);
        titleCol.addView(statusText);
        topBar.addView(titleCol, new LinearLayout.LayoutParams(0, -2, 1f));
        BdbUi.Key close = new BdbUi.Key(host, "收起");
        close.setOnClickListener(v -> panel.dismiss());
        topBar.addView(close, new LinearLayout.LayoutParams(dp(72), dp(30)));
        card.addView(topBar);
        refreshStateFromGame();

        LinearLayout.LayoutParams divLp = new LinearLayout.LayoutParams(-1, dp(1));
        divLp.topMargin = dp(4);
        divLp.bottomMargin = dp(4);
        card.addView(BdbUi.divider(host), divLp);

        card.addView(header("资源与解锁"));
        card.addView(row3(
                cmdBtn("金币 +10000", () -> runAct("金币 +10000", "money", 10000)),
                cmdBtn("货币 +5000", () -> runAct("货币 +5000", "currency", 5000)),
                cmdBtn("解锁全部飞船", () -> runAct("解锁全部飞船", "unlock_ships", 1))
        ));

        card.addView(header("战斗爽玩"));
        card.addView(row3(
                toggleBtn("无敌免伤", stHealth, on -> { stHealth = on; runAct("无敌免伤", "inf_health", on ? 1 : 0); }),
                toggleBtn("无限炸弹", stBomb, on -> { stBomb = on; runAct("无限炸弹", "inf_bomb", on ? 1 : 0); }),
                cmdBtn("立即回满血", () -> runAct("立即回满血", "replenish_hp", 0))
        ));

        card.addView(header("关卡与节奏"));
        BdbUi.Key kSlow = new BdbUi.Key(host, "子弹时间 0.7×" + (stSlow ? "：开" : "：关"));
        kSlow.setActive(stSlow);
        BdbUi.Key kFast = new BdbUi.Key(host, "加速 1.5×" + (stFast ? "：开" : "：关"));
        kFast.setActive(stFast);
        kSlow.setOnClickListener(v -> {
            stSlow = !stSlow;
            if (stSlow) stFast = false;
            kSlow.setActive(stSlow); kSlow.setText("子弹时间 0.7×" + (stSlow ? "：开" : "：关"));
            kFast.setActive(stFast); kFast.setText("加速 1.5×：关");
            runAct(stSlow ? "子弹时间 0.7×" : "恢复原速 1.0×", "speed", stSlow ? 70 : 100);
        });
        kFast.setOnClickListener(v -> {
            stFast = !stFast;
            if (stFast) stSlow = false;
            kFast.setActive(stFast); kFast.setText("加速 1.5×" + (stFast ? "：开" : "：关"));
            kSlow.setActive(stSlow); kSlow.setText("子弹时间 0.7×：关");
            runAct(stFast ? "加速 1.5×" : "恢复原速 1.0×", "speed", stFast ? 150 : 100);
        });
        card.addView(row3(
                cmdBtn("解锁全关卡", () -> runAct("解锁全部关卡与难度", "unlock_levels", 1)),
                kSlow,
                cmdBtn("关闭全部作弊", () -> {
                    stHealth = stBomb = stSlow = stFast = false;
                    runAct("已关闭全部作弊", "disable_all", 0);
                    panel.dismiss();
                })
        ));

        panel.setOnDismissListener(d -> {
            if (dockBar != null) {
                dockBar.bringToFront();
                syncEdgeTab();
            }
        });
        panel.setContentView(backdrop);
        w.getDecorView().setSystemUiVisibility(0x1706);
        panel.show();
        w.setLayout(-1, -1);
        w.clearFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE);
        BdbApp.displayWindow(w, true);
    }
}
