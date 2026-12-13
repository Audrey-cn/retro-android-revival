package local.xcom;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import java.io.IOException;

/** Automatic offline startup, before the original OBB check and native engine startup.
 *  Plain black window with native widgets; nothing is shown when no preparation is needed. */
public final class LanguageActivity extends Activity {
    private static final String PREFS = "local_xcom";
    private static final String LANGUAGE = "language";
    private static final Object PREPARE_LOCK = new Object();
    private String selection;
    private int selectedFps;
    private boolean busy;
    private volatile boolean destroyed;
    private LinearLayout panel;
    private TextView heading, error;
    private Button retry;
    private ProgressBar progress;

    private int dp(float n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }

    @Override protected void onCreate(Bundle saved) {
        setTheme(android.R.style.Theme_DeviceDefault_NoActionBar_Fullscreen);
        super.onCreate(saved);
        // When returning via launcher icon while UE3JavaApp is already alive in this task,
        // close immediately so the existing game resumes in-place instead of restarting.
        if (!isTaskRoot()) {
            finish();
            overridePendingTransition(0, 0);
            return;
        }
        SharedPreferences settings = getSharedPreferences(PREFS, MODE_PRIVATE);
        selection = settings.getString("pending", settings.getString(LANGUAGE, "zh"));
        selectedFps = GameApp.sanitizeFps(settings.getInt("pending_fps", settings.getInt("fps", 60)));
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        if (Build.VERSION.SDK_INT >= 29) root.setForceDarkAllowed(false);
        panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setGravity(Gravity.CENTER);
        progress = new ProgressBar(this);
        progress.setIndeterminate(true);
        panel.addView(progress, dp(40), dp(40));
        heading = new TextView(this);
        heading.setTextSize(16);
        heading.setTextColor(0xffe0e0e0);
        heading.setGravity(Gravity.CENTER);
        heading.setPadding(0, dp(14), 0, 0);
        panel.addView(heading, -2, -2);
        error = new TextView(this);
        error.setTextSize(13);
        error.setTextColor(0xffb0b0b0);
        error.setGravity(Gravity.CENTER);
        panel.addView(error, -2, -2);
        retry = new Button(this);
        retry.setAllCaps(false);
        retry.setVisibility(View.GONE);
        retry.setOnClickListener(v -> startGame(selection, selectedFps));
        LinearLayout.LayoutParams action = new LinearLayout.LayoutParams(dp(180), -2);
        action.topMargin = dp(14);
        panel.addView(retry, action);
        root.addView(panel, new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER));
        setContentView(root);
        // Normal launch & fast locale/FPS switch (<0.2s): stay pure black, hand straight into the game's yellow emblem loader.
        GameApp app = (GameApp) getApplication();
        if (app.isReady(selection, selectedFps) || app.isFastSwitchReady()) panel.setVisibility(View.GONE);
        if (Build.VERSION.SDK_INT >= 28) LaunchFactory.quick = settings.contains("pending") || settings.contains("pending_fps");
        startGame(selection, selectedFps);
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused && Build.VERSION.SDK_INT >= 19) {
            getWindow().getDecorView().setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
        }
    }

    private void startGame(final String language, final int fps) {
        if (busy) return;
        busy = true;
        retry.setVisibility(View.GONE);
        progress.setVisibility(View.VISIBLE);
        heading.setText("zh".equals(language) ? "正在载入游戏…" : "Loading game…");
        error.setText("");
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        new Thread(() -> {
            try {
                synchronized (PREPARE_LOCK) {
                    if (destroyed) return;
                    ((GameApp) getApplication()).prepare(language, fps);
                    SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
                    if (!prefs.edit().putString(LANGUAGE, language).putInt("fps", fps)
                            .remove("pending").remove("pending_fps").commit()) {
                        throw new IOException("Preferences were not saved");
                    }
                }
                runOnUiThread(() -> {
                    if (destroyed || isFinishing()) return;
                    try {
                        GameApp.prepared = true;
                        startActivity(new Intent().setClassName(
                                LanguageActivity.this, "com.tt2kgames.xcomew.UE3JavaApp"));
                        finish();
                        overridePendingTransition(0, 0);
                    } catch (RuntimeException failure) {
                        GameApp.prepared = false;
                        failed(failure);
                    }
                });
            } catch (Exception failure) {
                runOnUiThread(() -> failed(failure));
            }
        }, "xcom-language").start();
    }

    private void failed(Exception failure) {
        Log.e("XcomLanguage", "Could not prepare or start the game", failure);
        if (destroyed || isFinishing()) return;
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        busy = false;
        boolean zh = "zh".equals(selection);
        panel.setVisibility(View.VISIBLE);
        progress.setVisibility(View.GONE);
        retry.setText(zh ? "重试" : "Retry");
        retry.setVisibility(View.VISIBLE);
        heading.setText(zh ? "无法启动" : "Unable to start");
        error.setText(zh ? "启动失败，请检查游戏数据后重试" : "Check the game files and try again.");
    }

    @Override protected void onDestroy() {
        destroyed = true;
        super.onDestroy();
    }
}
