package local.xcom;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.ResultReceiver;
import android.os.SystemClock;
import android.util.Log;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.TextView;

/** Silent pure-black handoff while the old UE3 process exits, leading straight into the native yellow emblem loader. */
public final class ReloadActivity extends Activity {
    private final Handler main = new Handler(Looper.getMainLooper());
    private boolean active, sent, restarted;
    private IBinder engine;
    private TextView text;
    private long deadline;
    private boolean english;
    private final Runnable check = new Runnable() {
        @Override public void run() {
            if (!active || restarted || isFinishing()) return;
            if (!engine.pingBinder()) {
                restarted = true;
                Log.i("XcomLanguage", "Game closed, starting new locale");
                Intent i = new Intent(ReloadActivity.this, LanguageActivity.class);
                i.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP);
                startActivity(i);
                finish();
                overridePendingTransition(0, 0);
            } else if (SystemClock.elapsedRealtime() < deadline) {
                main.postDelayed(this, 60);
            } else {
                text.setText(english ? "Cannot reload. Tap to go back." : "重载失败，点此返回。");
                text.setOnClickListener(v -> finish());
            }
        }
    };
    @Override public void onCreate(Bundle state) {
        setTheme(android.R.style.Theme_DeviceDefault_NoActionBar_Fullscreen);
        super.onCreate(state);
        engine = getIntent().getExtras().getBinder("engine");
        english = getIntent().getBooleanExtra("english", false);
        if (engine == null || !engine.pingBinder()) { finish(); return; }
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().getDecorView().setSystemUiVisibility(0x1706);
        text = new TextView(this);
        text.setGravity(Gravity.CENTER);
        text.setTextColor(0xffe0e0e0);
        text.setBackgroundColor(Color.BLACK);
        text.setTextSize(15);
        setContentView(text);
    }
    @Override protected void onResume() {
        super.onResume();
        active = true;
        if (engine == null) return;
        main.postDelayed(() -> {
            if (!active || isFinishing()) return;
            if (!sent) {
                sent = true;
                ResultReceiver exit = getIntent().getParcelableExtra("exit");
                if (exit == null) { finish(); return; }
                deadline = SystemClock.elapsedRealtime() + 8000;
                exit.send(1, null);
            }
            check.run();
        }, 120);
    }
    @Override protected void onPause() {
        active = false;
        main.removeCallbacksAndMessages(null);
        super.onPause();
    }
    @Override public void onBackPressed() { if (!sent) super.onBackPressed(); }
}
