package app.luckbunny.luck_bunny

import android.annotation.SuppressLint
import android.app.Activity
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageInstaller
import android.os.Handler
import android.os.Looper
import androidx.core.content.ContextCompat
import java.io.File
import java.util.UUID

/** Android 5 and 6: use a session, never a file:// URI or a public APK. */
internal class LegacyInstaller(private val activity: Activity) : BroadcastReceiver() {
    private val handler = Handler(Looper.getMainLooper())
    private var session: PackageInstaller.Session? = null
    private var callback: ((UpdateFailure?) -> Unit)? = null
    private var registered = false
    private val action = "${activity.packageName}.install.${UUID.randomUUID()}"

    fun stage(file: File) {
        val manager = activity.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        params.setAppPackageName(activity.packageName)
        params.setSize(file.length())
        val id = manager.createSession(params)
        try {
            val active = manager.openSession(id)
            session = active
            active.openWrite("base.apk", 0, file.length()).use { stream ->
                file.inputStream().use { it.copyTo(stream) }
                active.fsync(stream)
            }
        } catch (_: Exception) {
            session?.close()
            manager.abandonSession(id)
            throw installerError()
        }
    }

    // Only called on API 21–23. Android supplies the confirmation intent in the callback.
    @SuppressLint("UnspecifiedImmutableFlag")
    fun request(done: (UpdateFailure?) -> Unit) {
        callback = done
        try {
            ContextCompat.registerReceiver(activity, this, IntentFilter(action), ContextCompat.RECEIVER_NOT_EXPORTED)
            registered = true
            val intent = Intent(action).setPackage(activity.packageName)
            val status = PendingIntent.getBroadcast(activity, 0, intent, PendingIntent.FLAG_ONE_SHOT)
            handler.postDelayed({ complete(installerError()) }, 60_000)
            checkNotNull(session).commit(status.intentSender)
        } catch (_: Exception) {
            complete(installerError())
        }
    }

    @Suppress("DEPRECATION")
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != action || callback == null) return
        try {
            check(intent.getIntExtra(PackageInstaller.EXTRA_STATUS, Int.MIN_VALUE) == PackageInstaller.STATUS_PENDING_USER_ACTION)
            val confirm = checkNotNull(intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT))
            activity.startActivity(confirm)
            session?.close()
            session = null
            complete(null)
        } catch (_: Exception) {
            complete(installerError())
        }
    }

    private fun complete(error: UpdateFailure?) {
        val done = callback
        close()
        done?.invoke(error)
    }

    fun close() {
        handler.removeCallbacksAndMessages(null)
        callback = null
        if (registered) activity.unregisterReceiver(this)
        registered = false
        session?.let { active ->
            runCatching { active.abandon() }
            active.close()
        }
        session = null
    }
}
