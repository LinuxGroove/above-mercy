package com.linuxgroove.abovemercy;

import android.graphics.Point;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.system.ErrnoException;
import android.system.Os;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;

import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.core.view.WindowInsetsControllerCompat;

import com.google.androidgamesdk.GameActivity;

/**
 * The window the game draws in; the game itself is crates/android.
 * It has a process of its own, since starting the game holds this thread up.
 */
public class MainActivity extends GameActivity {
    static {
        System.loadLibrary("above_mercy_android");
    }

    /** How many lines of picture the game draws; the screen stretches them. */
    private static final int LINES = 720;

    @Override
    protected void onCreate(Bundle state) {
        // a phone's own size is several times what its graphics can fill with
        // this much water, so the game draws a smaller picture. Fingers are
        // still told in the screen's own points, so the game needs to know.
        Point screen = new Point();
        getWindowManager().getDefaultDisplay().getRealSize(screen);
        float scale = Math.min(1f, LINES / (float) Math.min(screen.x, screen.y));
        try {
            Os.setenv("ABOVE_MERCY_TOUCH_SCALE", Float.toString(scale), true);
        } catch (ErrnoException e) {
            scale = 1f;
        }
        super.onCreate(state);
        if (scale < 1f) {
            mSurfaceView.getHolder().setFixedSize(Math.round(Math.max(screen.x, screen.y) * scale), Math.round(Math.min(screen.x, screen.y) * scale));
        }
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        hideBars();
        // the game's own surface is black until it has made the canyon
        View loading = Loading.view(this);
        addContentView(loading, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        Handler later = new Handler(Looper.getMainLooper());
        later.post(new Runnable() {
            @Override
            public void run() {
                if (Loading.drawn(MainActivity.this).exists()) {
                    ((ViewGroup) loading.getParent()).removeView(loading);
                } else {
                    later.postDelayed(this, 100);
                }
            }
        });
    }

    @Override
    public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused) {
            hideBars();
        }
    }

    @Override
    protected void onDestroy() {
        // the game can start only once in a process, so the next start gets a new process
        android.os.Process.killProcess(android.os.Process.myPid());
        super.onDestroy();
    }

    /** The whole screen is the game's; a swipe from an edge shows the bars a moment. */
    private void hideBars() {
        WindowCompat.setDecorFitsSystemWindows(getWindow(), false);
        WindowInsetsControllerCompat bars = WindowCompat.getInsetsController(getWindow(), getWindow().getDecorView());
        bars.setSystemBarsBehavior(WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
        bars.hide(WindowInsetsCompat.Type.systemBars());
    }
}
