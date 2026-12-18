package app.luckbunny.luck_bunny

import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private var proof: ProofDocuments? = null
    private var updates: AppUpdates? = null

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (proof?.handleResult(requestCode, resultCode, data) != true) {
            super.onActivityResult(requestCode, resultCode, data)
        }
    }

    override fun cleanUpFlutterEngine(engine: FlutterEngine) {
        updates?.close()
        updates = null
        proof?.close()
        proof = null
        super.cleanUpFlutterEngine(engine)
    }

    override fun configureFlutterEngine(engine: FlutterEngine) {
        super.configureFlutterEngine(engine)
        updates = AppUpdates(this, engine.dartExecutor.binaryMessenger)
        proof = ProofDocuments(this, engine.dartExecutor.binaryMessenger)
        engine.platformViewsController.registry.registerViewFactory(
            "app.luckbunny/form-preview", FormPreviewFactory()
        )
        MethodChannel(engine.dartExecutor.binaryMessenger, "app.luckbunny/browser")
            .setMethodCallHandler { call, result ->
                if (call.method == "naver") {
                    try {
                        NaverFormActivity.launch(this, call.arguments)
                        result.success(null)
                    } catch (_: Exception) {
                        result.error("naver", "Unable to open form", null)
                    }
                    return@setMethodCallHandler
                }
                if (call.method != "open") {
                    result.notImplemented()
                    return@setMethodCallHandler
                }
                val uri = Uri.parse(call.arguments as? String ?: "")
                if (uri.scheme !in listOf("http", "https") || uri.host.isNullOrEmpty() || uri.userInfo != null) {
                    result.error("invalid", "Invalid link", null)
                    return@setMethodCallHandler
                }
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
                    result.success(null)
                } catch (_: ActivityNotFoundException) {
                    result.error("browser", "Browser not found", null)
                }
            }
    }
}
