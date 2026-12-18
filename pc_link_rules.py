"""Shared PC/Vercel allowlist for final public participation URLs."""
import re


# Keep in sync with public.lucky_pc_links in pc_links.sql. No generic redirects,
# private prefilled answers, arbitrary query parameters or credential-bearing URLs.
_DESTINATION = re.compile(
    r"https://(?:"
    r"docs[.]google[.]com/forms/d/(?:e/)?[A-Za-z0-9_-]{12,180}/viewform"
    r"|form[.]naver[.]com/response/[A-Za-z0-9_-]{5,100}"
    r"|forms[.]gle/[A-Za-z0-9_-]{5,80}"
    r"|bizformplus[.]kakao[.]com[?]formId=MA-[0-9]{1,12}"
    r"|(?:www[.])?instagram[.]com/(?:[A-Za-z0-9_.]{1,40}/)?(?:p|reel|tv)/[A-Za-z0-9_-]{1,100}/?"
    r"|(?:www[.])?facebook[.]com/[A-Za-z0-9_.-]{1,100}/(?:posts|videos)/[A-Za-z0-9_-]{1,200}/?"
    r"|www[.]youtube[.]com/watch[?]v=[A-Za-z0-9_-]{11}"
    r"|blog[.]naver[.]com/[A-Za-z0-9_.-]{1,64}/[0-9]{1,30}/?"
    r"|(?:x|twitter)[.]com/[a-zA-Z0-9_]{1,40}/status/[0-9]{1,32}/?)"
)


def allowed_destination(url) -> bool:
    return (isinstance(url, str) and "/../" not in url and "/./" not in url
            and _DESTINATION.fullmatch(url) is not None)
