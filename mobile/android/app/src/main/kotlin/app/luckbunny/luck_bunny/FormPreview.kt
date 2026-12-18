package app.luckbunny.luck_bunny

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Color
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.webkit.HttpAuthHandler
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import io.flutter.plugin.common.StandardMessageCodec
import io.flutter.plugin.platform.PlatformView
import io.flutter.plugin.platform.PlatformViewFactory

/** Only a canonical form URL crosses the platform boundary, never draft data. */
internal class FormPreviewFactory : PlatformViewFactory(StandardMessageCodec.INSTANCE) {
    override fun create(context: Context, viewId: Int, args: Any?): PlatformView =
        FormPreview(context, args as? String ?: "")
}

private class FormPreview(context: Context, private val target: String) : PlatformView {
    companion object {
        // Match formAddress(short: false), rejecting queries, fragments and redirects.
        private val naver = Regex("""https://form\.naver\.com/response/[a-zA-Z0-9_-]{5,100}""")
        private val google = Regex("""https://docs\.google\.com/forms/d/(?:e/)?[a-zA-Z0-9_-]{12,180}/viewform""")
        private const val unavailable = "이 화면에서 설문을 열 수 없습니다. 브라우저에서 확인해 주세요."
        private const val external = "로그인이나 다른 페이지로 이동하려면 브라우저에서 열어 주세요."
    }

    private val panel = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        setBackgroundColor(Color.WHITE)
        isSaveEnabled = false
    }
    private val progress = ProgressBar(context, null, android.R.attr.progressBarStyleHorizontal).apply {
        isIndeterminate = true
        contentDescription = "설문 불러오는 중"
    }
    private val notice = TextView(context).apply {
        val inset = (16 * resources.displayMetrics.density).toInt()
        setPadding(inset, inset, inset, inset)
        setTextColor(Color.rgb(47, 84, 71))
        accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        visibility = View.GONE
    }
    private var browser: WebView? = null

    init {
        panel.addView(progress)
        panel.addView(notice)
        if (!naver.matches(target) && !google.matches(target)) {
            showNotice(unavailable)
        } else {
            try {
                val web = WebView(context)
                browser = web
                web.configureForSurvey()
                web.webViewClient = Client()
                panel.addView(web, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
                web.loadUrl(target)
            } catch (_: Exception) {
                dispose()
                showNotice(unavailable)
            }
        }
    }

    private fun showNotice(message: String) {
        progress.visibility = View.GONE
        notice.text = message
        notice.visibility = View.VISIBLE
    }

    private inner class Client : WebViewClient() {
        private fun block(url: String?): Boolean {
            if (url == target) return false
            showNotice(external)
            return true
        }

        @Deprecated("Used by Android 5 and 6")
        override fun shouldOverrideUrlLoading(view: WebView, url: String?) = block(url)

        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean =
            if (request.isForMainFrame) block(request.url.toString()) else request.url.scheme != "https"

        // Also check main-frame POSTs, which can bypass shouldOverrideUrlLoading.
        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
            if (request.isForMainFrame && request.url.toString() != target) {
                view.post { if (browser === view) showNotice(external) }
                return WebResourceResponse("text/plain", "UTF-8", null)
            }
            if (request.url.scheme != "https") return WebResourceResponse("text/plain", "UTF-8", null)
            return null
        }

        override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) {
            if (browser !== view) return
            if (block(url)) {
                view.stopLoading()
                view.visibility = View.GONE
                return
            }
            notice.visibility = View.GONE
            progress.visibility = View.VISIBLE
        }

        override fun onPageFinished(view: WebView, url: String?) {
            if (browser === view) progress.visibility = View.GONE
        }

        override fun onReceivedHttpAuthRequest(view: WebView, handler: HttpAuthHandler, host: String?, realm: String?) {
            handler.cancel()
            showNotice(external)
        }

        @Deprecated("Main-frame errors, including on Android 5 and 6")
        override fun onReceivedError(view: WebView, code: Int, description: String?, failingUrl: String?) {
            if (browser === view) showNotice(unavailable)
        }

        override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, response: WebResourceResponse) {
            if (browser === view && request.isForMainFrame) showNotice(unavailable)
        }

        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            if (browser === view) {
                dispose()
                showNotice(unavailable)
            }
            return true
        }
    }

    override fun getView(): View = panel

    override fun dispose() {
        val web = browser ?: return
        browser = null
        panel.removeView(web)
        web.destroy()
    }
}
