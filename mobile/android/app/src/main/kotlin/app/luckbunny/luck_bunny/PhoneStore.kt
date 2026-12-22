package app.luckbunny.luck_bunny

import android.content.Context
import android.os.Build
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.annotation.RequiresApi
import io.flutter.plugin.common.BinaryMessenger
import io.flutter.plugin.common.MethodChannel
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * App-private storage (backup is off). The kept login session is sealed with
 * AES-GCM under a key that stays inside the Android Keystore.
 */
class PhoneStore(context: Context, messenger: BinaryMessenger) {
    private val prefs = context.getSharedPreferences("phone_store", Context.MODE_PRIVATE)
    private val supported = Build.VERSION.SDK_INT >= Build.VERSION_CODES.M

    init {
        MethodChannel(messenger, "app.luckbunny/store").setMethodCallHandler { call, result ->
            try {
                when (call.method) {
                    "supported" -> result.success(supported)
                    "get" -> {
                        val key = call.argument<String>("key")
                        if (key !in PLAIN) result.error("invalid", "Unknown key", null)
                        else result.success(prefs.getString(key, null))
                    }
                    "set" -> {
                        val key = call.argument<String>("key")
                        val value = call.argument<String>("value")
                        if (key !in PLAIN || (value?.length ?: 0) > LIMIT) {
                            result.error("invalid", "Invalid value", null)
                        } else {
                            prefs.edit().apply { if (value == null) remove(key) else putString(key, value) }.apply()
                            result.success(null)
                        }
                    }
                    "saveLogin" -> {
                        val value = call.argument<String>("value")
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && value != null && value.length <= 16384) {
                            prefs.edit().putString(LOGIN, seal(value)).apply()
                            result.success(null)
                        } else {
                            result.error("invalid", "Unable to keep login", null)
                        }
                    }
                    "readLogin" -> {
                        val sealed = prefs.getString(LOGIN, null)
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && sealed != null) {
                            val value = try {
                                open(sealed)
                            } catch (_: Exception) {
                                // The key was reset (for example a new screen lock). Forget the login.
                                prefs.edit().remove(LOGIN).apply()
                                null
                            }
                            result.success(value)
                        } else {
                            result.success(null)
                        }
                    }
                    "clearLogin" -> {
                        prefs.edit().remove(LOGIN).apply()
                        result.success(null)
                    }
                    else -> result.notImplemented()
                }
            } catch (_: Exception) {
                result.error("store", "Storage is unavailable", null)
            }
        }
    }

    @RequiresApi(Build.VERSION_CODES.M)
    private fun key(): SecretKey {
        val store = KeyStore.getInstance(KEYSTORE).apply { load(null) }
        (store.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE)
        generator.init(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build()
        )
        return generator.generateKey()
    }

    @RequiresApi(Build.VERSION_CODES.M)
    private fun seal(text: String): String {
        val cipher = Cipher.getInstance(CIPHER)
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val sealed = cipher.doFinal(text.toByteArray(Charsets.UTF_8))
        return Base64.encodeToString(cipher.iv, Base64.NO_WRAP) + ":" +
            Base64.encodeToString(sealed, Base64.NO_WRAP)
    }

    @RequiresApi(Build.VERSION_CODES.M)
    private fun open(stored: String): String {
        val (iv, sealed) = stored.split(":", limit = 2).map { Base64.decode(it, Base64.NO_WRAP) }
        val cipher = Cipher.getInstance(CIPHER)
        cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, iv))
        return String(cipher.doFinal(sealed), Charsets.UTF_8)
    }

    companion object {
        private val PLAIN = listOf("keepLogin", "counts", "follows")
        private const val LIMIT = 1_000_000
        private const val LOGIN = "login"
        private const val KEYSTORE = "AndroidKeyStore"
        private const val ALIAS = "luck_bunny_login"
        private const val CIPHER = "AES/GCM/NoPadding"
    }
}
