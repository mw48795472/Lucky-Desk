package app.luckbunny.luck_bunny

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.webkit.ConsoleMessage
import android.webkit.CookieManager
import android.webkit.HttpAuthHandler
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/** One reviewed hand-off to an exact Naver form. No JS bridge or submission API. */
class NaverFormActivity : Activity() {
    companion object {
        private val form = Regex("""https://form\.naver\.com/response/[a-zA-Z0-9_-]{5,100}""")
        private val qid = Regex("[1-9][0-9]{0,9}")

        // Never put answers into an Intent, URL or saved instance state.
        private var pending: Pair<String, JSONObject>? = null

        fun launch(from: Activity, arguments: Any?) {
            val input = arguments as Map<*, *>
            val url = input["url"] as String
            val rows = input["rows"] as List<*>
            require(form.matches(url) && rows.size in 1..12)
            val selected = JSONArray()
            for (item in rows) {
                val row = item as Map<*, *>
                val question = row["question"] as String
                val answer = row["answer"] as String
                require(question.isNotBlank() && question.codePointCount(0, question.length) <= 600)
                require(answer.isNotBlank() && answer.codePointCount(0, answer.length) <= 1000)
                require(row["type"] == "SHORT_TEXT" || row["type"] == "LONG_TEXT")
                require((row["page"] as Int) > 0 && qid.matches(row["qid"] as String))
                val entry = JSONObject()
                for (name in listOf("question", "answer", "page", "type", "qid")) {
                    entry.put(name, row[name])
                }
                selected.put(entry)
            }
            val packet = JSONObject().put("url", url).put("rows", selected)
            val key = UUID.randomUUID().toString()
            pending = key to packet
            try {
                from.startActivity(Intent(from, NaverFormActivity::class.java).putExtra("key", key))
            } catch (failure: Exception) {
                pending = null
                throw failure
            }
        }
    }

    private lateinit var target: String
    private lateinit var notice: TextView
    private var packet: JSONObject? = null
    private var browser: WebView? = null
    @Volatile private var installed = false

    @SuppressLint("SetJavaScriptEnabled")
    @Suppress("DEPRECATION")
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        val handoff = pending
        if (handoff == null || handoff.first != intent.getStringExtra("key")) {
            finish()
            return
        }
        pending = null
        packet = handoff.second
        target = handoff.second.getString("url")
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            fitsSystemWindows = true
        }
        val controls = LinearLayout(this)
        controls.addView(Button(this).apply {
            text = "앱으로 돌아가기"
            setOnClickListener { finish() }
        }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        controls.addView(Button(this).apply {
            text = "원본 열기"
            setOnClickListener {
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(target)).addCategory(Intent.CATEGORY_BROWSABLE))
                } catch (_: Exception) {
                    notice.text = "브라우저가 없습니다. 앱에서 답변을 복사해 주세요."
                }
            }
        }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        content.addView(controls)
        notice = TextView(this).apply {
            text = "네이버폼에서 빈칸만 채웁니다. 내용을 확인하고 직접 제출하세요."
            setPadding(24, 8, 24, 16)
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        content.addView(notice)
        setContentView(content)
        try {
            val web = WebView(this)
            browser = web
            web.isSaveEnabled = false
            if (Build.VERSION.SDK_INT >= 26) {
                web.importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
            }
            web.settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                allowFileAccess = false
                allowContentAccess = false
                allowFileAccessFromFileURLs = false
                allowUniversalAccessFromFileURLs = false
                javaScriptCanOpenWindowsAutomatically = false
                saveFormData = false
                savePassword = false
                mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
                cacheMode = WebSettings.LOAD_NO_CACHE
            }
            CookieManager.getInstance().setAcceptThirdPartyCookies(web, false)
            web.webChromeClient = object : WebChromeClient() {
                override fun onConsoleMessage(message: ConsoleMessage?) = true
            }
            web.webViewClient = FormClient()
            content.addView(web, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
            web.loadUrl(target)
        } catch (_: Exception) {
            unavailable()
        }
    }

    private fun unavailable() {
        packet = null
        notice.text = "자동 입력이 어렵습니다. 앱에서 답변을 복사한 뒤 원본을 열어 주세요."
    }

    private fun allowed(url: String?): Boolean {
        if (url == target) return true
        // A human submission may show a receipt on the same host.
        if (!installed || url == null || !url.startsWith("https://form.naver.com/")) return false
        val path = Uri.parse(url).path ?: return false
        val original = Uri.parse(target).path ?: return false
        return !path.startsWith("/response/") || path == original || path.startsWith("$original/")
    }

    private inner class FormClient : WebViewClient() {
        private fun block(url: String?): Boolean {
            if (allowed(url)) return false
            notice.text = "로그인이나 다른 페이지 이동은 원본을 열어 진행하세요."
            return true
        }

        @Deprecated("Used by Android 5 and 6")
        override fun shouldOverrideUrlLoading(view: WebView, url: String?) = block(url)

        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean =
            if (request.isForMainFrame) block(request.url.toString()) else request.url.scheme != "https"

        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
            if (request.isForMainFrame && !allowed(request.url.toString())) {
                return WebResourceResponse("text/plain", "UTF-8", null)
            }
            return null
        }

        override fun onReceivedHttpAuthRequest(view: WebView, handler: HttpAuthHandler, host: String?, realm: String?) {
            handler.cancel()
            unavailable()
        }

        @Deprecated("Main-frame errors, including on Android 5")
        override fun onReceivedError(view: WebView, code: Int, description: String?, failingUrl: String?) {
            unavailable()
        }

        override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, response: WebResourceResponse) {
            if (request.isForMainFrame) unavailable()
        }

        override fun onPageStarted(view: WebView, url: String?, favicon: android.graphics.Bitmap?) {
            if (!allowed(url)) {
                view.stopLoading()
                unavailable()
            }
        }

        override fun onPageFinished(view: WebView, url: String?) {
            val data = packet ?: return
            if (url != target || view.url != target || view !== browser || installed || isFinishing) return
            packet = null
            try {
                val helper = assets.open("assist/fill.js").bufferedReader(Charsets.UTF_8).use { it.readText() }
                val json = data.toString().replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
                    .replace("<", "\\u003c").replace(">", "\\u003e")
                // Recheck inside the document to close races with redirects or history changes.
                val source = """
                    (() => {
                      if (window !== window.top || location.href !== ${JSONObject.quote(target)}) return false;
                      $helper
                      return installLuckBunnyNaver($json);
                    })()
                """.trimIndent()
                view.evaluateJavascript(source) { result ->
                    if (browser === view) {
                        if (result == "true") installed = true else unavailable()
                    }
                }
            } catch (_: Exception) {
                unavailable()
            }
        }
    }

    override fun onDestroy() {
        packet = null
        browser?.let { web ->
            browser = null
            (web.parent as? ViewGroup)?.removeView(web)
            web.stopLoading()
            web.destroy()
        }
        super.onDestroy()
    }
}
