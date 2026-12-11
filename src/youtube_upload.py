# src/youtube_upload.py
# SceneStory — 완성된 본편·쇼츠를 YouTube Data API v3 로 채널에 바로 올린다.
#
# 하는 일 (한 편 기준)
#   ① 영상 올리기 (videos.insert · 끊겨도 이어 올리는 '재개 가능 업로드', 8MB 조각 → 진행률 표시)
#   ② 섬네일 넣기 (thumbnails.set · 쇼츠는 처리 완료 뒤에만 가능해서 처리 끝날 때까지 기다렸다가)
#   ③ 재생목록 넣기 (playlistItems.insert)
#   쇼츠 설명란에는 먼저 올린 본편 주소를 한 줄 넣는다.
#   (쇼츠의 '관련 동영상'은 API 에 그런 칸이 없어 스튜디오에서 직접 골라야 한다 — 2026-12-11 공식 문서 확인)
#
# Streamlit Secrets (저장소에는 절대 넣지 않음):
#   YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET   구글 클라우드 'OAuth 클라이언트 ID' (웹 애플리케이션)
#   YOUTUBE_REDIRECT_URI                       이 앱 주소 (예: https://xxxx.streamlit.app/) — 클라이언트에 등록한 주소와 글자까지 같게
#   YOUTUBE_REFRESH_TOKEN                      앱의 '구글 계정 연결'로 받은 값
#
# 할당량 (2026-12 공식 문서): videos.insert 는 따로 하루 100회, 나머지는 하루 10,000 단위를 나눠 씀
#   thumbnails.set 50 · playlistItems.insert 50 · playlists.list 1 · channels.list 1 · videos.list 1
#   → 하루 본편 1 + 쇼츠 1 이면 약 200~250 단위.

import json
import os
import time
from urllib.parse import urlencode

import requests

SCOPE = "https://www.googleapis.com/auth/youtube"     # 업로드 + 섬네일 + 재생목록
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD_API = "https://www.googleapis.com/upload/youtube/v3"
CONNECT_STATE = "yt_connect"           # 구글이 앱으로 돌려보낼 때 붙는 표시 (다른 주소 파라미터와 구분)
CHUNK = 8 * 1024 * 1024                # 8MB 조각 (256KB 의 배수여야 함)
CATEGORY_ENTERTAINMENT = "24"

KEY_NAMES = ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REDIRECT_URI", "YOUTUBE_REFRESH_TOKEN"]


class YTError(RuntimeError):
    pass


def _k(keys: dict, name: str) -> str:
    return str((keys or {}).get(name, "") or "").strip()


def can_connect(keys: dict) -> bool:
    """구글 계정 연결 버튼을 띄울 수 있는지 (클라이언트 ID·비밀번호·앱 주소가 있음)."""
    return all(_k(keys, n) for n in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REDIRECT_URI"))


def configured(keys: dict) -> bool:
    """바로 올릴 수 있는지 (리프레시 토큰까지 있음)."""
    return all(_k(keys, n) for n in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"))


# ─────────────────────────────────────────────────────────────────────────────
# 구글 계정 연결 (처음 한 번)
# ─────────────────────────────────────────────────────────────────────────────
def auth_link(keys: dict) -> str:
    q = {
        "client_id": _k(keys, "YOUTUBE_CLIENT_ID"),
        "redirect_uri": _k(keys, "YOUTUBE_REDIRECT_URI"),
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",       # 리프레시 토큰 받기
        "prompt": "consent",            # 다시 연결할 때도 리프레시 토큰을 새로 주게
        "include_granted_scopes": "true",
        "state": CONNECT_STATE,
    }
    return AUTH_URL + "?" + urlencode(q)


def exchange_code(keys: dict, code: str) -> dict:
    r = requests.post(TOKEN_URL, data={
        "code": code,
        "client_id": _k(keys, "YOUTUBE_CLIENT_ID"),
        "client_secret": _k(keys, "YOUTUBE_CLIENT_SECRET"),
        "redirect_uri": _k(keys, "YOUTUBE_REDIRECT_URI"),
        "grant_type": "authorization_code",
    }, timeout=30)
    data = _json(r)
    if r.status_code != 200 or "error" in data:
        raise YTError(_explain(r, data))
    return data


# ─────────────────────────────────────────────────────────────────────────────
# 접근 토큰 (1시간짜리 · 리프레시 토큰으로 자동 갱신)
# ─────────────────────────────────────────────────────────────────────────────
_TOKEN = {"value": "", "until": 0.0, "for": ""}


def access_token(keys: dict) -> str:
    rt = _k(keys, "YOUTUBE_REFRESH_TOKEN")
    if _TOKEN["value"] and _TOKEN["for"] == rt and time.time() < _TOKEN["until"] - 120:
        return _TOKEN["value"]
    r = requests.post(TOKEN_URL, data={
        "client_id": _k(keys, "YOUTUBE_CLIENT_ID"),
        "client_secret": _k(keys, "YOUTUBE_CLIENT_SECRET"),
        "refresh_token": rt,
        "grant_type": "refresh_token",
    }, timeout=30)
    data = _json(r)
    if r.status_code != 200 or "access_token" not in data:
        if data.get("error") == "invalid_grant":
            raise YTError("구글 연결이 만료되었거나 취소되었습니다. 'OAuth 동의 화면'이 '테스트' 상태면 7일마다 끊깁니다 — "
                          "'프로덕션으로 게시'로 바꾼 뒤 앱에서 '구글 계정 다시 연결'을 눌러 새 토큰을 Secrets 에 넣어 주세요.")
        raise YTError(_explain(r, data))
    _TOKEN.update(value=data["access_token"], until=time.time() + int(data.get("expires_in", 3600)), **{"for": rt})
    return _TOKEN["value"]


def _json(r) -> dict:
    try:
        return r.json()
    except Exception:
        return {}


def _explain(r, data: dict = None) -> str:
    data = data if data is not None else _json(r)
    err = data.get("error")
    if isinstance(err, dict):
        reasons = ",".join(e.get("reason", "") for e in err.get("errors") or [] if isinstance(e, dict))
        msg = err.get("message", "")
        hint = ""
        if "quotaExceeded" in reasons or "uploadLimitExceeded" in reasons:
            hint = " — 오늘 할당량을 다 썼습니다. 한국 시간 오후 4~5시(미국 태평양 자정)에 다시 채워집니다."
        elif "youtubeSignupRequired" in reasons:
            hint = " — 연결한 구글 계정에 유튜브 채널이 없습니다. SceneStory 채널을 가진 계정(브랜드 계정이면 그 채널)을 골라 다시 연결해 주세요."
        elif "forbidden" in reasons or r.status_code == 403:
            hint = " — 권한 문제입니다. 구글 계정 연결 때 SceneStory 채널을 골랐는지 확인해 주세요."
        return f"YouTube 오류 {r.status_code} ({reasons or 'unknown'}): {msg}{hint}"
    if err:
        return f"구글 인증 오류 {r.status_code}: {err} {data.get('error_description', '')}".strip()
    return f"YouTube 응답 {r.status_code}: {r.text[:300]}"


def _call(keys: dict, method: str, path: str, params: dict = None, body: dict = None) -> dict:
    h = {"Authorization": f"Bearer {access_token(keys)}"}
    r = requests.request(method, f"{API}/{path}", params=params, json=body, headers=h, timeout=60)
    data = _json(r)
    if r.status_code >= 300:
        raise YTError(_explain(r, data))
    return data


# ─────────────────────────────────────────────────────────────────────────────
# 채널 · 재생목록
# ─────────────────────────────────────────────────────────────────────────────
def my_channel(keys: dict) -> dict:
    d = _call(keys, "GET", "channels", {"part": "snippet", "mine": "true"})
    items = d.get("items") or []
    if not items:
        raise YTError("연결한 구글 계정에서 유튜브 채널을 찾지 못했습니다.")
    return {"id": items[0]["id"], "title": items[0]["snippet"].get("title", "")}


def my_playlists(keys: dict) -> list:
    out, token = [], ""
    for _ in range(10):
        p = {"part": "snippet", "mine": "true", "maxResults": 50}
        if token:
            p["pageToken"] = token
        d = _call(keys, "GET", "playlists", p)
        out += [{"id": it["id"], "title": it["snippet"].get("title", "")} for it in d.get("items") or []]
        token = d.get("nextPageToken", "")
        if not token:
            break
    return out


# 엔진의 재생목록 이름(rodoku.PLAYLISTS) → 채널 재생목록 제목에 들어 있을 만한 말 (감동편·사랑편·추억편·통쾌편)
_PLAYLIST_WORDS = [
    (("感動",), ("感動", "감동")),
    (("恋",), ("恋", "사랑", "愛")),
    (("懐かし",), ("懐かし", "추억", "思い出")),
    (("スカッと",), ("スカッと", "통쾌", "逆転")),
]


def guess_playlist(playlists: list, wanted: str) -> str:
    """엔진이 고른 재생목록 이름과 가장 맞는 채널 재생목록 id. 없으면 ''."""
    wanted = (wanted or "").strip()
    if not wanted:
        return ""
    for p in playlists:
        if p["title"].strip() == wanted:
            return p["id"]
    head = wanted.split("｜")[0]
    for p in playlists:
        if head and head in p["title"]:
            return p["id"]
    for keys_in_wanted, words in _PLAYLIST_WORDS:
        if any(k in wanted for k in keys_in_wanted):
            for p in playlists:
                if any(w in p["title"] for w in words):
                    return p["id"]
    return ""


# ─────────────────────────────────────────────────────────────────────────────
# 올리기
# ─────────────────────────────────────────────────────────────────────────────
def _clean(text: str, limit: int) -> str:
    return str(text or "").replace("<", "＜").replace(">", "＞").strip()[:limit]


def clean_tags(tags) -> list:
    out, total = [], 0
    for t in tags or []:
        t = str(t).replace("#", "").replace("<", "").replace(">", "").replace(",", " ").strip()
        if len(t) < 2 or len(t) > 100 or t in out:
            continue
        add = len(t) + (2 if " " in t else 0) + (1 if out else 0)   # 띄어쓰기 있는 태그는 따옴표로 세어진다
        if total + add > 480:
            break
        out.append(t)
        total += add
    return out


def video_body(meta: dict) -> dict:
    status = {
        "privacyStatus": meta.get("privacy", "private"),
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": bool(meta.get("synthetic", True)),   # AI 음성·AI 그림 → '변경되거나 합성된 콘텐츠: 예'
        "embeddable": True,
    }
    if meta.get("publish_at"):                     # 예약 공개: 비공개로 올리고 시각이 되면 공개
        status["privacyStatus"] = "private"
        status["publishAt"] = meta["publish_at"]
    return {
        "snippet": {
            "title": _clean(meta.get("title"), 100),
            "description": _clean(meta.get("description"), 5000),
            "tags": clean_tags(meta.get("tags")),
            "categoryId": meta.get("category", CATEGORY_ENTERTAINMENT),
            "defaultLanguage": meta.get("lang", "ja"),
            "defaultAudioLanguage": meta.get("lang", "ja"),
        },
        "status": status,
    }


def upload_video(keys: dict, path: str, meta: dict, progress=None, should_stop=None) -> str:
    """디스크의 영상 파일을 조각으로 올리고 video id 를 돌려준다. 파일을 메모리에 통째로 올리지 않는다."""
    total = os.path.getsize(path)
    if total <= 0:
        raise YTError("올릴 영상 파일이 비어 있습니다.")
    params = {"uploadType": "resumable", "part": "snippet,status",
              "notifySubscribers": "true" if meta.get("notify", True) else "false"}
    h = {"Authorization": f"Bearer {access_token(keys)}", "Content-Type": "application/json; charset=UTF-8",
         "X-Upload-Content-Length": str(total), "X-Upload-Content-Type": "video/mp4"}
    r = requests.post(f"{UPLOAD_API}/videos", params=params, headers=h,
                      data=json.dumps(video_body(meta)).encode("utf-8"), timeout=60)
    if r.status_code != 200 or not r.headers.get("Location"):
        raise YTError(_explain(r))
    session = r.headers["Location"]

    def ask_status():
        """어디까지 받았는지 묻는다 → (끝났으면 video id, 다음에 보낼 위치)."""
        q = requests.put(session, timeout=60, headers={
            "Authorization": f"Bearer {access_token(keys)}",
            "Content-Length": "0", "Content-Range": f"bytes */{total}"})
        if q.status_code in (200, 201):
            return _json(q).get("id", ""), total
        if q.status_code == 308:
            rng = q.headers.get("Range", "")
            return "", (int(rng.rsplit("-", 1)[-1]) + 1 if rng else 0)
        raise YTError(_explain(q))

    sent, fails, last_err = 0, 0, ""
    with open(path, "rb") as f:
        while True:
            if should_stop and should_stop():
                raise YTError("중지했습니다. 끝까지 안 올라간 영상은 유튜브에 만들어지지 않습니다.")
            r = None
            if sent < total:
                f.seek(sent)
                chunk = f.read(CHUNK)
                try:
                    r = requests.put(session, data=chunk, timeout=300, headers={
                        "Authorization": f"Bearer {access_token(keys)}",
                        "Content-Length": str(len(chunk)),
                        "Content-Range": f"bytes {sent}-{sent + len(chunk) - 1}/{total}",
                    })
                except requests.RequestException as e:
                    last_err = str(e)
            if r is not None and r.status_code in (200, 201):
                vid = _json(r).get("id", "")
                if not vid:
                    raise YTError(f"업로드는 끝났지만 영상 id 를 받지 못했습니다: {r.text[:200]}")
                if progress:
                    progress(total, total)
                return vid
            if r is not None and r.status_code == 308:      # 이 조각까지 받았음 → 다음 조각
                rng = r.headers.get("Range", "")
                sent = int(rng.rsplit("-", 1)[-1]) + 1 if rng else 0
                fails = 0
                if progress:
                    progress(sent, total)
                continue
            if r is not None and r.status_code < 500 and r.status_code not in (408, 429):
                raise YTError(_explain(r))
            if r is not None:
                last_err = _explain(r)
            # 연결 끊김 · 5xx → 잠시 쉬고, 어디까지 받았는지 물어본 뒤 이어서
            fails += 1
            if fails > 6:
                raise YTError(f"업로드가 계속 끊깁니다: {last_err}")
            time.sleep(min(60, 2 ** fails))
            try:
                vid, sent = ask_status()
                if vid:
                    if progress:
                        progress(total, total)
                    return vid
            except requests.RequestException as e:
                last_err = str(e)


def wait_processed(keys: dict, video_id: str, timeout: int = 900, should_stop=None, say=None) -> str:
    """유튜브 쪽 처리가 끝날 때까지 기다린다 (쇼츠 섬네일은 처리 뒤에만 넣을 수 있음). 마지막 상태를 돌려준다."""
    t0, status = time.time(), ""
    while time.time() - t0 < timeout:
        if should_stop and should_stop():
            return status
        d = _call(keys, "GET", "videos", {"part": "processingDetails,status", "id": video_id})
        items = d.get("items") or []
        if items:
            status = (items[0].get("processingDetails") or {}).get("processingStatus", "") or \
                     (items[0].get("status") or {}).get("uploadStatus", "")
            if status in ("succeeded", "processed", "failed", "rejected", "terminated"):
                return status
        if say:
            say(f"유튜브 처리 기다리는 중 ({int(time.time() - t0)}초)")
        time.sleep(15)
    return status


def set_thumbnail(keys: dict, video_id: str, image_path: str) -> None:
    ctype = "image/png" if image_path.lower().endswith(".png") else "image/jpeg"
    with open(image_path, "rb") as f:
        data = f.read()                          # 섬네일은 수백 KB 라 그대로 보낸다
    r = requests.post(f"{UPLOAD_API}/thumbnails/set", params={"videoId": video_id, "uploadType": "media"},
                      headers={"Authorization": f"Bearer {access_token(keys)}", "Content-Type": ctype},
                      data=data, timeout=120)
    if r.status_code >= 300:
        raise YTError(_explain(r))


def add_to_playlist(keys: dict, playlist_id: str, video_id: str) -> None:
    _call(keys, "POST", "playlistItems", {"part": "snippet"},
          {"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}})


def watch_url(video_id: str, short: bool = False) -> str:
    return f"https://youtube.com/shorts/{video_id}" if short else f"https://youtu.be/{video_id}"


def studio_url(video_id: str) -> str:
    return f"https://studio.youtube.com/video/{video_id}/edit"
