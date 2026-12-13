package local.bdb;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.os.Build;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Neon synthwave / cyber-arcade tactical UI components styled for Beat Da Beat. */
final class BdbUi {
    static final int BG_DIM = 0xb805030b;
    static final int NEON_PINK = 0xffff38a8;
    static final int NEON_CYAN = 0xff3df5ff;
    static final int NEON_DIM = 0xff6e3c7a;
    static final int TEXT_MAIN = 0xfff5ecff;
    static final int TEXT_LABEL = 0xffb89ad4;

    static int dp(Context c, float n) {
        return Math.round(n * c.getResources().getDisplayMetrics().density);
    }

    static TextView label(Context c, String text, float dpSize, int color, boolean bold) {
        TextView t = new TextView(c);
        t.setText(text);
        t.setTextSize(TypedValue.COMPLEX_UNIT_DIP, dpSize);
        t.setTextColor(color);
        t.setTypeface(bold ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
        t.setShadowLayer(dp(c, 2f), 0f, dp(c, 0.5f), 0xcc000000);
        if (Build.VERSION.SDK_INT >= 29) t.setForceDarkAllowed(false);
        return t;
    }

    static View divider(Context c) {
        View v = new View(c);
        v.setBackgroundColor(0x66ff38a8);
        return v;
    }

    static final class Frame extends LinearLayout {
        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint linePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private final int cutDp;
        private int gradH, gradW;

        Frame(Context c, int cutDp) {
            super(c);
            this.cutDp = cutDp;
            setOrientation(VERTICAL);
            setWillNotDraw(false);
            if (Build.VERSION.SDK_INT >= 29) setForceDarkAllowed(false);
        }

        private static void buildChamfer(Path out, float l, float t, float r, float b, float tip) {
            out.reset();
            out.moveTo(l, t);
            out.lineTo(r - tip, t);
            out.lineTo(r, t + tip);
            out.lineTo(r, b);
            out.lineTo(l + tip, b);
            out.lineTo(l, b - tip);
            out.close();
        }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight();
            if (w <= 0 || h <= 0) return;
            float tip = dp(getContext(), cutDp);
            float e = dp(getContext(), 1.2f);
            buildChamfer(path, e, e, w - e, h - e, tip);

            if ((int) h != gradH) {
                gradH = (int) h;
                fillPaint.setShader(new LinearGradient(0, 0, 0, h,
                        new int[]{0xf2170a26, 0xf60a0514, 0xf2140822},
                        new float[]{0f, 0.5f, 1f}, Shader.TileMode.CLAMP));
            }
            fillPaint.setStyle(Paint.Style.FILL);
            canvas.drawPath(path, fillPaint);

            canvas.save();
            canvas.clipPath(path);
            linePaint.setShader(null);
            linePaint.setStyle(Paint.Style.STROKE);
            linePaint.setStrokeWidth(1f);
            linePaint.setColor(0x10ff38a8);
            float step = Math.max(3f, dp(getContext(), 4f));
            for (float y = step; y < h; y += step) {
                canvas.drawLine(e, y, w - e, y, linePaint);
            }
            canvas.restore();

            if ((int) w != gradW) {
                gradW = (int) w;
                linePaint.setShader(new LinearGradient(0, 0, w, h,
                        new int[]{NEON_CYAN, NEON_PINK}, null, Shader.TileMode.CLAMP));
            }
            linePaint.setStyle(Paint.Style.STROKE);
            linePaint.setStrokeWidth(dp(getContext(), 2f));
            canvas.drawPath(path, linePaint);
            super.onDraw(canvas);
        }
    }

    static final class Key extends Button {
        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint strokePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private boolean active;
        private int cachedH, cachedState = -1;

        Key(Context c, String text) {
            super(c);
            setText(text);
            setAllCaps(false);
            setBackgroundDrawable(null);
            if (Build.VERSION.SDK_INT >= 21) setStateListAnimator(null);
            if (Build.VERSION.SDK_INT >= 29) setForceDarkAllowed(false);
            setSingleLine(true);
            setGravity(Gravity.CENTER);
            setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13.5f);
            setTypeface(Typeface.DEFAULT_BOLD);
            int pad = dp(c, 6);
            setPadding(pad, 0, pad, 0);
            if (Build.VERSION.SDK_INT >= 26) {
                setAutoSizeTextTypeUniformWithConfiguration(10, 14, 1, TypedValue.COMPLEX_UNIT_DIP);
            }
            refreshColors();
        }

        void setActive(boolean on) {
            this.active = on;
            refreshColors();
            invalidate();
        }

        private void refreshColors() {
            setTextColor(active ? 0xffffffff : TEXT_MAIN);
            setShadowLayer(dp(getContext(), active ? 3f : 1.5f), 0f, dp(getContext(), 0.5f),
                    active ? 0xbbff38a8 : 0xcc000000);
        }

        private void ensureGradient(float h, int state) {
            if ((int) h == cachedH && state == cachedState) return;
            cachedH = (int) h;
            cachedState = state;
            int top, bot;
            if (state == 2) {
                top = 0xff9e1c68; bot = 0xff520d3c;
            } else if (state == 1) {
                top = 0xff701654; bot = 0xff3b0b30;
            } else {
                top = 0xeb201133; bot = 0xeb10081c;
            }
            fillPaint.setShader(new LinearGradient(0, 0, 0, h, top, bot, Shader.TileMode.CLAMP));
        }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight();
            if (w <= 0 || h <= 0) return;
            float tip = dp(getContext(), 6.5f);
            float e = dp(getContext(), 1f);
            canvas.save();
            canvas.translate(getScrollX(), getScrollY());
            path.reset();
            path.moveTo(e, e);
            path.lineTo(w - tip, e);
            path.lineTo(w - e, tip);
            path.lineTo(w - e, h - e);
            path.lineTo(tip, h - e);
            path.lineTo(e, h - tip);
            path.close();

            int state = isPressed() ? 2 : (active ? 1 : 0);
            ensureGradient(h, state);
            fillPaint.setStyle(Paint.Style.FILL);
            canvas.drawPath(path, fillPaint);

            strokePaint.setStyle(Paint.Style.STROKE);
            strokePaint.setStrokeWidth(dp(getContext(), active ? 1.8f : 1.2f));
            strokePaint.setColor(active || isPressed() ? NEON_PINK : NEON_DIM);
            canvas.drawPath(path, strokePaint);

            if (active) {
                strokePaint.setStrokeWidth(dp(getContext(), 3f));
                strokePaint.setColor(NEON_CYAN);
                canvas.drawLine(e * 2.5f, tip * 0.85f, e * 2.5f, h - tip * 0.85f, strokePaint);
            }
            canvas.restore();
            super.onDraw(canvas);
        }
    }

    static final class EdgeTab extends Button {
        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint strokePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private boolean active;

        EdgeTab(Context c, String text) {
            super(c);
            setText(text);
            setAllCaps(false);
            setBackgroundDrawable(null);
            if (Build.VERSION.SDK_INT >= 21) setStateListAnimator(null);
            if (Build.VERSION.SDK_INT >= 29) setForceDarkAllowed(false);
            setSingleLine(true);
            setGravity(Gravity.CENTER);
            setTextSize(TypedValue.COMPLEX_UNIT_DIP, 13f);
            setTypeface(Typeface.DEFAULT_BOLD);
            setPadding(0, 0, 0, 0);
            refreshColors();
        }

        void setActive(boolean on) {
            this.active = on;
            refreshColors();
            invalidate();
        }

        private void refreshColors() {
            setTextColor(active ? NEON_PINK : NEON_CYAN);
            setShadowLayer(dp(getContext(), 2f), 0f, 0f, active ? 0x99ff38a8 : 0x883df5ff);
        }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight();
            if (w <= 0 || h <= 0) return;
            float tip = dp(getContext(), 6f);
            float e = dp(getContext(), 1.2f);
            path.reset();
            path.moveTo(e, e);
            path.lineTo(w - tip, e);
            path.lineTo(w - e, tip);
            path.lineTo(w - e, h - e);
            path.lineTo(tip, h - e);
            path.lineTo(e, h - tip);
            path.close();

            fillPaint.setStyle(Paint.Style.FILL);
            fillPaint.setColor(isPressed() ? 0xe838104a : 0xd40c0618);
            canvas.drawPath(path, fillPaint);

            strokePaint.setStyle(Paint.Style.STROKE);
            strokePaint.setStrokeWidth(dp(getContext(), 1.8f));
            strokePaint.setColor(active ? NEON_PINK : NEON_CYAN);
            canvas.drawPath(path, strokePaint);
            super.onDraw(canvas);
        }
    }
}
