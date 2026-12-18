@file:Suppress("DEPRECATION")

package app.luckbunny.luck_bunny

import android.app.Activity
import android.content.ClipData
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import androidx.core.content.pm.PackageInfoCompat
import io.flutter.plugin.common.BinaryMessenger
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.util.UUID
import java.util.concurrent.Executors

/** Explicit, user-confirmed updates. No scheduled downloads or silent installs. */
internal class AppUpdates(private val activity: Activity, messenger: BinaryMessenger) {
    private val channel = MethodChannel(messenger, "app.luckbunny/updates")
    private val worker = Executors.newSingleThreadExecutor()
    private val packages = activity.packageManager
    private val packageId = activity.packageName
    private val cache = File(activity.cacheDir, "updates")
    private val staging = File(activity.cacheDir, "update-staging")
    private val flags = if (Build.VERSION.SDK_INT >= 28) PackageManager.GET_SIGNING_CERTIFICATES
        else PackageManager.GET_SIGNATURES
    private var pending: MethodChannel.Result? = null
    private var legacy: LegacyInstaller? = null

    init {
        channel.setMethodCallHandler(::handle)
        worker.execute {
            // Keep recent files available while the system installer holds its URI.
            val stale = System.currentTimeMillis() - 24L * 60 * 60 * 1000
            for (folder in listOf(staging, cache)) {
                folder.listFiles()?.filter { it.lastModified() < stale }?.forEach { it.delete() }
            }
        }
    }

    fun close() {
        channel.setMethodCallHandler(null)
        legacy?.close()
        pending?.error("closed", "업데이트 화면이 닫혔습니다.", null)
        pending = null
        worker.shutdownNow()
    }

    private fun handle(call: MethodCall, result: MethodChannel.Result) {
        if (call.method == "info") {
            try {
                val info = packages.getPackageInfo(packageId, 0)
                result.success(mapOf("version" to info.versionName, "code" to PackageInfoCompat.getLongVersionCode(info)))
            } catch (_: Exception) {
                result.error("info", "설치된 앱 정보를 확인하지 못했습니다.", null)
            }
            return
        }
        if (call.method != "install") return result.notImplemented()
        if (pending != null) return result.error("busy", "이미 업데이트를 준비하고 있습니다.", null)
        val release = UpdateRelease.parse(call.arguments)
            ?: return result.error("invalid", "업데이트 정보를 확인해 주세요.", null)
        try {
            if (!release.newerThan(packages.getPackageInfo(packageId, 0).versionName)) {
                return result.error("version", "현재 설치된 버전보다 새로운 앱만 설치할 수 있습니다.", null)
            }
            if (Build.VERSION.SDK_INT >= 26 && !packages.canRequestPackageInstalls()) {
                activity.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageId")))
                return result.success("permission")
            }
        } catch (_: Exception) {
            return result.error("permission", "설정에서 이 앱의 설치 권한을 확인해 주세요.", null)
        }
        pending = result
        worker.execute {
            try {
                prepare(release, result)
            } catch (e: UpdateFailure) {
                activity.runOnUiThread { finish(result, e) }
            } catch (_: Exception) {
                activity.runOnUiThread {
                    finish(result, UpdateFailure("download", "업데이트 파일을 내려받지 못했습니다. 연결을 확인하고 다시 시도하세요."))
                }
            }
        }
    }

    private fun prepare(release: UpdateRelease, result: MethodChannel.Result) {
        staging.mkdirs()
        cache.mkdirs()
        // A retry after dismissing the installer supersedes the previous copy.
        cache.listFiles()?.filter { it.extension == "apk" }?.forEach { it.delete() }
        val temp = File.createTempFile("update-", ".apk", staging)
        try {
            release.download(temp)
            if (Thread.currentThread().isInterrupted) return
            verify(temp, release)
            if (Build.VERSION.SDK_INT < 24) {
                // Older package installers may reject content URIs. Stage only the verified bytes.
                val installer = LegacyInstaller(activity)
                installer.stage(temp)
                activity.runOnUiThread {
                    if (pending !== result || !activity.hasWindowFocus()) {
                        installer.close()
                        finish(result, installerError())
                    } else {
                        legacy = installer
                        installer.request { error -> finish(result, error) }
                    }
                }
                return
            }
            val apk = File(cache, "${UUID.randomUUID()}.apk")
            check(temp.renameTo(apk))
            activity.runOnUiThread {
                try {
                    check(pending === result && activity.hasWindowFocus())
                    val uri = FileProvider.getUriForFile(activity, "$packageId.updates", apk)
                    val intent = Intent(Intent.ACTION_INSTALL_PACKAGE).apply {
                        setDataAndType(uri, "application/vnd.android.package-archive")
                        clipData = ClipData.newRawUri("APK", uri)
                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    }
                    activity.startActivity(intent)
                    finish(result)
                } catch (_: Exception) {
                    apk.delete()
                    finish(result, installerError())
                }
            }
        } finally {
            temp.delete()
        }
    }

    private fun verify(file: File, release: UpdateRelease) {
        val installed = packages.getPackageInfo(packageId, flags)
        val candidate = packages.getPackageArchiveInfo(file.absolutePath, flags)
        if (candidate == null || candidate.packageName != packageId) {
            throw UpdateFailure("package", "이 앱의 업데이트 파일이 아닙니다.")
        }
        if (candidate.versionName != release.version || !release.newerThan(installed.versionName) ||
            PackageInfoCompat.getLongVersionCode(candidate) <= PackageInfoCompat.getLongVersionCode(installed)) {
            throw UpdateFailure("version", "업데이트 버전이 설치된 앱 또는 배포 정보와 맞지 않습니다.")
        }
        fun signers(info: PackageInfo) = if (Build.VERSION.SDK_INT >= 28) {
            info.signingInfo?.apkContentsSigners?.toSet()
        } else info.signatures?.toSet()
        val trusted = signers(installed)
        if (trusted.isNullOrEmpty() || trusted != signers(candidate)) {
            throw UpdateFailure("signer", "설치된 앱과 업데이트 파일의 서명이 다릅니다.")
        }
    }

    private fun finish(result: MethodChannel.Result, error: UpdateFailure? = null) {
        if (pending !== result) return
        legacy = null
        pending = null
        if (error == null) result.success("installer") else result.error(error.code, error.message, null)
    }
}

internal fun installerError() = UpdateFailure("installer", "설치 화면을 열지 못했습니다. 앱에서 다시 시도하세요.")
