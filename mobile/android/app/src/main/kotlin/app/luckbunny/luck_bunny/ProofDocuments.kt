package app.luckbunny.luck_bunny

import android.app.Activity
import android.content.ContentResolver
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ColorSpace
import android.graphics.ImageDecoder
import android.graphics.Matrix
import android.media.ExifInterface
import android.net.Uri
import android.os.Build
import io.flutter.plugin.common.BinaryMessenger
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.nio.ByteBuffer
import java.util.concurrent.Executors
import kotlin.math.roundToInt

/** The system grants access to one user-selected document. No retained grants or temporary files. */
internal class ProofDocuments(private val activity: Activity, messenger: BinaryMessenger) {
    private val channel = MethodChannel(messenger, "app.luckbunny/proof")
    private val worker = Executors.newSingleThreadExecutor()
    private class Request(val code: Int, val result: MethodChannel.Result, val png: ByteArray?)
    private var pending: Request? = null

    init {
        channel.setMethodCallHandler(::start)
    }

    fun close() {
        channel.setMethodCallHandler(null)
        pending?.result?.error("closed", "이미지 작업이 취소됐습니다.", null)
        pending = null
        worker.shutdownNow()
    }

    private fun start(call: MethodCall, result: MethodChannel.Result) {
        if (pending != null) return result.error("busy", "진행 중인 이미지 작업을 마쳐 주세요.", null)
        val request = when (call.method) {
            "pick" -> Request(PICK, result, null)
            "save" -> {
                val bytes = call.arguments as? ByteArray
                if (bytes == null || !isProofPng(bytes)) {
                    return result.error("invalid", "저장할 PNG 이미지를 확인해 주세요.", null)
                }
                Request(SAVE, result, bytes)
            }
            else -> return result.notImplemented()
        }
        val intent = if (request.code == PICK) {
            Intent(Intent.ACTION_OPEN_DOCUMENT).setType("image/*")
        } else {
            Intent(Intent.ACTION_CREATE_DOCUMENT).setType("image/png")
                .putExtra(Intent.EXTRA_TITLE, "구독인증.png")
        }
        intent.addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_LOCAL_ONLY, true)
        pending = request
        try {
            activity.startActivityForResult(intent, request.code)
        } catch (_: Exception) {
            pending = null
            result.error("picker", "기기의 파일 선택 화면을 열 수 없습니다.", null)
        }
    }

    fun handleResult(requestCode: Int, resultCode: Int, data: Intent?): Boolean {
        if (requestCode != PICK && requestCode != SAVE) return false
        val request = pending?.takeIf { it.code == requestCode } ?: return true
        val uri = data?.data
        if (resultCode != Activity.RESULT_OK || uri == null || uri.scheme != "content") {
            pending = null
            if (resultCode == Activity.RESULT_CANCELED) {
                request.result.success(if (requestCode == PICK) null else false)
            } else {
                request.result.error("document", "선택한 파일에 접근할 수 없습니다.", null)
            }
            return true
        }

        val resolver = activity.applicationContext.contentResolver
        worker.execute {
            val value = try {
                if (request.png == null) {
                    normalizedPng(readImage(resolver, uri))
                } else {
                    checkNotNull(resolver.openOutputStream(uri, "wt")).use { it.write(request.png) }
                    true
                }
            } catch (_: Exception) {
                null
            } catch (_: OutOfMemoryError) {
                null
            }
            activity.runOnUiThread {
                if (pending !== request) return@runOnUiThread
                pending = null
                when {
                    value != null -> request.result.success(value)
                    requestCode == SAVE -> request.result.error("save", "이미지를 저장하지 못했습니다. 저장 위치와 여유 공간을 확인하세요.", null)
                    else -> request.result.error("image", "이미지를 읽지 못했습니다. 24MB, 8천만 화소 이내의 사진을 선택하세요.", null)
                }
            }
        }
        return true
    }
}

private const val PICK = 0x4951
private const val SAVE = 0x4952
private const val MAX_SOURCE = 24 * 1024 * 1024
private const val EDGE = 2560

private fun isProofPng(bytes: ByteArray): Boolean {
    if (bytes.size !in 33..(32 * 1024 * 1024)) return false
    val header = ByteBuffer.wrap(bytes)
    return header.long == 0x89504E470D0A1A0AuL.toLong() &&
        header.int == 13 && header.int == 0x49484452 && // IHDR
        header.int in 1..EDGE && header.int in 1..EDGE
}

// Some document providers return a stream of unknown length. Bound both cases
// before decoding, and use the same bytes for the header and the final image.
private fun readImage(resolver: ContentResolver, uri: Uri): ByteArray =
    checkNotNull(resolver.openAssetFileDescriptor(uri, "r")).use { file ->
        val length = file.length
        require(length in -1L..MAX_SOURCE.toLong() && length != 0L)
        file.createInputStream().use { input ->
            if (length > 0) {
                ByteArray(length.toInt()).also {
                    DataInputStream(input).readFully(it)
                    require(input.read() == -1)
                }
            } else {
                val output = ByteArrayOutputStream()
                val buffer = ByteArray(32 * 1024)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    require(count > 0 && output.size() + count <= MAX_SOURCE)
                    output.write(buffer, 0, count)
                }
                output.toByteArray()
            }
        }
    }

private fun checkSize(width: Int, height: Int) {
    require(width in 1..32768 && height in 1..32768 && width.toLong() * height <= 80_000_000L)
}

private fun normalizedPng(bytes: ByteArray): ByteArray {
    val bitmap = if (Build.VERSION.SDK_INT >= 28) {
        // ImageDecoder handles all EXIF orientations before rendering.
        val source = ImageDecoder.createSource(ByteBuffer.wrap(bytes))
        ImageDecoder.decodeBitmap(source) { decoder, info, _ ->
            val width = info.size.width
            val height = info.size.height
            checkSize(width, height)
            decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
            decoder.setTargetColorSpace(ColorSpace.get(ColorSpace.Named.SRGB))
            val longest = maxOf(width, height)
            if (longest > EDGE) {
                val scale = EDGE.toDouble() / longest
                decoder.setTargetSize(
                    maxOf(1, (width * scale).roundToInt()), maxOf(1, (height * scale).roundToInt())
                )
            }
        }
    } else {
        decodeLegacy(bytes)
    }
    try {
        check(maxOf(bitmap.width, bitmap.height) <= EDGE)
        // Re-encode pixels only, stripping location, camera tags and embedded thumbnails.
        val output = ByteArrayOutputStream()
        check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, output))
        return output.toByteArray()
    } finally {
        bitmap.recycle()
    }
}

private fun decodeLegacy(bytes: ByteArray): Bitmap {
    val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(bytes, 0, bytes.size, options)
    checkSize(options.outWidth, options.outHeight)
    options.inJustDecodeBounds = false
    options.inSampleSize = 1
    while (maxOf(options.outWidth, options.outHeight) > EDGE * options.inSampleSize) {
        options.inSampleSize *= 2
    }
    val orientation = if (Build.VERSION.SDK_INT >= 24 && options.outMimeType == "image/jpeg") {
        ExifInterface(ByteArrayInputStream(bytes)).getAttributeInt(ExifInterface.TAG_ORIENTATION, 1)
    } else 1
    val original = checkNotNull(BitmapFactory.decodeByteArray(bytes, 0, bytes.size, options))
    val matrix = Matrix()
    when (orientation) {
        2 -> matrix.setScale(-1f, 1f)
        3 -> matrix.setRotate(180f)
        4 -> matrix.setScale(1f, -1f)
        5, 6 -> matrix.setRotate(90f)
        7, 8 -> matrix.setRotate(-90f)
    }
    if (orientation == 5 || orientation == 7) matrix.postScale(-1f, 1f)
    if (matrix.isIdentity) return original
    return Bitmap.createBitmap(original, 0, 0, original.width, original.height, matrix, true)
        .also { if (it !== original) original.recycle() }
}
