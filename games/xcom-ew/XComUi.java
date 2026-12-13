package local.xcom;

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

/** Native XCOM: Enemy Within tactical holographic UI primitives:
 *  metallic-glass gradients, micro-scanlines, specular bevels, and chamfered corner accents. */
final class XComUi {
    static final int BG_DIM = 0xbe01070c;
    static final int BG_PANEL = 0xf2040d14;
    static final int BORDER_CYAN = 0xff63eae8;
    static final int BORDER_GLOW = 0xff98fffb;
    static final int BORDER_DIM = 0xff3b7382;
    static final int TEXT_LABEL = 0xff7aeef0;
    static final int TEXT_MAIN = 0xffe6fcff;
    static final int TEXT_WARN = 0xffffc470;

    static int dp(Context c, float n) {
        return Math.round(n * c.getResources().getDisplayMetrics().density);
    }

    static TextView label(Context c, String text, float sp, int color, boolean bold) {
        TextView v = new TextView(c);
        v.setText(text);
        v.setTextSize(TypedValue.COMPLEX_UNIT_DIP, sp);
        v.setTextColor(color);
        v.setGravity(Gravity.CENTER_VERTICAL);
        if (bold) v.setTypeface(Typeface.DEFAULT_BOLD);
        v.setShadowLayer(dp(c, 1.5f), 0f, dp(c, 0.5f), 0xaa000000);
        return v;
    }

    static View divider(Context c) {
        return new View(c) {
            private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
            private LinearGradient grad;
            private int lastW;
            @Override protected void onDraw(Canvas canvas) {
                int w = getWidth(), h = getHeight();
                if (w <= 0 || h <= 0) return;
                if (w != lastW || grad == null) {
                    lastW = w;
                    grad = new LinearGradient(0, 0, w, 0,
                            new int[]{0xaa63eae8, 0x7763eae8, 0x1163eae8},
                            new float[]{0f, 0.55f, 1f}, Shader.TileMode.CLAMP);
                    p.setShader(grad);
                }
                canvas.drawRect(0, 0, w, h, p);
            }
        };
    }

    /** Chamfered holographic tactical container with metallic gradient, scanlines, inner bezel & corner accents. */
    static final class Frame extends LinearLayout {
        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint linePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private final Path innerPath = new Path();
        private final int cutDp;
        private int gradH;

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
            float e = dp(getContext(), 1);
            buildChamfer(path, e, e, w - e, h - e, tip);

            if ((int) h != gradH) {
                gradH = (int) h;
                fillPaint.setShader(new LinearGradient(0, 0, 0, h,
                        new int[]{0xf2091c29, 0xf5030c13, 0xf2061621},
                        new float[]{0f, 0.45f, 1f}, Shader.TileMode.CLAMP));
            }
            fillPaint.setStyle(Paint.Style.FILL);
            canvas.drawPath(path, fillPaint);

            // Clipped tactical micro-scanlines & top glass specular rim
            canvas.save();
            canvas.clipPath(path);
            linePaint.setStyle(Paint.Style.STROKE);
            linePaint.setStrokeWidth(1f);
            linePaint.setColor(0x0c7aeef0);
            float step = Math.max(3f, dp(getContext(), 3.5f));
            for (float y = step; y < h; y += step) {
                canvas.drawLine(e, y, w - e, y, linePaint);
            }
            linePaint.setStrokeWidth(dp(getContext(), 1.2f));
            linePaint.setColor(0x55a4ffff);
            canvas.drawLine(e, e + dp(getContext(), 1f), w - tip, e + dp(getContext(), 1f), linePaint);
            canvas.restore();

            // Inner hairline bezel
            float inset = dp(getContext(), 3.5f);
            if (w > inset * 4 && h > inset * 4) {
                buildChamfer(innerPath, inset, inset, w - inset, h - inset, Math.max(2f, tip - inset * 0.6f));
                linePaint.setStyle(Paint.Style.STROKE);
                linePaint.setStrokeWidth(dp(getContext(), 0.75f));
                linePaint.setColor(0x3363eae8);
                canvas.drawPath(innerPath, linePaint);
            }

            // Main outer cyan border
            linePaint.setStyle(Paint.Style.STROKE);
            linePaint.setStrokeWidth(dp(getContext(), 1.5f));
            linePaint.setColor(BORDER_CYAN);
            canvas.drawPath(path, linePaint);

            // Bright tactical corner accents along the chamfered diagonals
            linePaint.setStrokeWidth(dp(getContext(), 2.4f));
            linePaint.setColor(BORDER_GLOW);
            canvas.drawLine(w - tip, e, w - e, tip, linePaint);
            canvas.drawLine(e, h - tip, tip, h - e, linePaint);

            super.onDraw(canvas);
        }
    }

    /** Chamfered metallic-glass XComButton with specular top sheen, active glow & LED indicator. */
    static final class Key extends Button {
        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint strokePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private boolean active;
        private boolean accent;
        private int cachedH;
        private int cachedState = -1;

        Key(Context c, String text) {
            super(c);
            setText(text);
            setAllCaps(false);
            setBackgroundDrawable(null);
            if (Build.VERSION.SDK_INT >= 21) setStateListAnimator(null);
            if (Build.VERSION.SDK_INT >= 29) setForceDarkAllowed(false);
            setSingleLine(true);
            setGravity(Gravity.CENTER);
            setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14);
            setTypeface(Typeface.DEFAULT_BOLD);
            int pad = dp(c, 8);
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

        void setAccent(boolean on) {
            this.accent = on;
            refreshColors();
            invalidate();
        }

        private void refreshColors() {
            setTextColor(active || accent ? 0xffffffff : TEXT_MAIN);
            setShadowLayer(dp(getContext(), active ? 3f : 1.5f), 0f, dp(getContext(), 0.5f),
                    active ? 0x9933f0ff : 0xbb000000);
        }

        private void ensureGradient(float h, int state) {
            if ((int) h == cachedH && state == cachedState) return;
            cachedH = (int) h;
            cachedState = state;
            int top, mid, bot;
            if (state == 3) { // pressed
                top = 0xff2492ad; mid = 0xff146c84; bot = 0xff0c4759;
            } else if (state == 2) { // active
                top = 0xff1c7d96; mid = 0xff10596e; bot = 0xff093847;
            } else if (state == 1) { // accent
                top = 0xff12566b; mid = 0xff0a3b4c; bot = 0xff062633;
            } else { // default glossy XCOM slate
                top = 0xe8102938; mid = 0xe8071620; bot = 0xe8040e16;
            }
            fillPaint.setShader(new LinearGradient(0, 0, 0, h,
                    new int[]{top, mid, bot}, new float[]{0f, 0.48f, 1f}, Shader.TileMode.CLAMP));
        }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight();
            if (w <= 0 || h <= 0) return;
            float tip = dp(getContext(), 7);
            float e = dp(getContext(), 1);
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

            int state = isPressed() ? 3 : (active ? 2 : (accent ? 1 : 0));
            ensureGradient(h, state);
            fillPaint.setStyle(Paint.Style.FILL);
            canvas.drawPath(path, fillPaint);

            // Top specular glass highlight rim
            strokePaint.setStyle(Paint.Style.STROKE);
            strokePaint.setStrokeWidth(dp(getContext(), 1f));
            strokePaint.setColor(active || isPressed() ? 0x88ccffff : 0x3388e8f5);
            canvas.drawLine(e + dp(getContext(), 1.5f), e + dp(getContext(), 1.2f),
                    w - tip - dp(getContext(), 1f), e + dp(getContext(), 1.2f), strokePaint);

            // Outer chamfered border
            strokePaint.setStrokeWidth(dp(getContext(), active ? 1.8f : 1.2f));
            strokePaint.setColor(active || isPressed() ? BORDER_GLOW : accent ? BORDER_CYAN : BORDER_DIM);
            canvas.drawPath(path, strokePaint);

            // Glowing left status LED indicator when active
            if (active) {
                strokePaint.setStrokeWidth(dp(getContext(), 3f));
                strokePaint.setColor(BORDER_GLOW);
                canvas.drawLine(e * 2.6f, tip * 0.85f, e * 2.6f, h - tip * 0.85f, strokePaint);
            }
            canvas.restore();
            super.onDraw(canvas);
        }
    }

    /** Pixel-matched native XCOM tactical HUD micro-badge (matches Pause ||, End-Turn X, Camera icons):
     *  deep translucent black fill (#D001080C), crisp bright ice-cyan 2dp border (#92F2FA) & matching cyan glyphs;
     *  shifts to tactical amber gold (#F2C94C) when active (matching native ability highlight). */
    static final class HudBadge extends Button {
        static final int HUD_BG = 0xd201080d;
        static final int HUD_BG_PRESSED = 0xe80c3442;
        static final int HUD_CYAN = 0xff94f3fa;
        static final int HUD_AMBER = 0xfff2c94c;
        static final int HUD_AMBER_BG = 0xd82b2006;

        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint strokePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private boolean active;

        HudBadge(Context c, String text) {
            super(c);
            setText(text);
            setAllCaps(false);
            setBackgroundDrawable(null);
            if (Build.VERSION.SDK_INT >= 21) setStateListAnimator(null);
            if (Build.VERSION.SDK_INT >= 29) setForceDarkAllowed(false);
            setSingleLine(true);
            setGravity(Gravity.CENTER);
            setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12.5f);
            setTypeface(Typeface.DEFAULT_BOLD);
            int pad = dp(c, 4);
            setPadding(pad, 0, pad, 0);
            if (Build.VERSION.SDK_INT >= 26) {
                setAutoSizeTextTypeUniformWithConfiguration(9, 13, 1, TypedValue.COMPLEX_UNIT_DIP);
            }
            refreshColors();
        }

        void setActive(boolean on) {
            this.active = on;
            refreshColors();
            invalidate();
        }

        private void refreshColors() {
            int fg = active ? 0xffffe58f : HUD_CYAN;
            setTextColor(fg);
            setShadowLayer(dp(getContext(), 2f), 0f, 0f, active ? 0x88f2c94c : 0x6640e8ff);
        }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight();
            if (w <= 0 || h <= 0) return;
            float tip = dp(getContext(), 6.5f);
            float e = dp(getContext(), 1.2f);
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

            fillPaint.setStyle(Paint.Style.FILL);
            fillPaint.setColor(isPressed() ? HUD_BG_PRESSED : (active ? HUD_AMBER_BG : HUD_BG));
            canvas.drawPath(path, fillPaint);

            strokePaint.setStyle(Paint.Style.STROKE);
            strokePaint.setStrokeWidth(dp(getContext(), 1.8f));
            strokePaint.setColor(active ? HUD_AMBER : HUD_CYAN);
            canvas.drawPath(path, strokePaint);
            canvas.restore();
            super.onDraw(canvas);
        }
    }
}
