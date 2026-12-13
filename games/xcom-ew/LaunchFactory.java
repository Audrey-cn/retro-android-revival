package local.xcom;

import android.app.Activity;
import android.app.AppComponentFactory;
import android.content.Intent;
import android.os.Bundle;
import android.util.Log;

/** Android can restore the previous top activity in an entirely new process
 * after an update or memory pressure. No EGL surface or native state survives
 * such a restart. Route this case to the entry screen before creating UE3.
 * A regular resume within the current process does not replace the activity. */
public final class LaunchFactory extends AppComponentFactory {
    static volatile boolean quick;
    @Override
    public Activity instantiateActivity(ClassLoader loader, String name, Intent intent)
            throws ClassNotFoundException, IllegalAccessException, InstantiationException {
        if ("com.tt2kgames.xcomew.UE3JavaApp".equals(name) && !GameApp.prepared) {
            Log.i("XcomLaunch", "Restart via language screen before UE3 initialization");
            return new Restart();
        }
        return super.instantiateActivity(loader, name, intent);
    }

    public static final class Restart extends Activity {
        @Override protected void onCreate(Bundle saved) {
            super.onCreate(null);
            startActivity(new Intent(this, LanguageActivity.class));
            finish();
        }
    }
}
