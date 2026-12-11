# src/youtube_page.py
# SceneStory 朗読ドラマ 화면의 '📤 유튜브에 올리기' 상자 + 백그라운드 업로드 작업 + 구글 계정 연결 화면.
#
# 순서: 본편 먼저 → 쇼츠 (쇼츠 설명란에 방금 올린 본편 주소를 한 줄 넣는다).
# 기본은 '비공개'로 올린다. 작가님이 스튜디오에서 확인하고 공개하거나, 상자에서 '예약 공개'를 고른다.

import datetime as dt
import os
import time

import requests

from src import hasira as hz
from src import youtube_upload as YT

JST = dt.timezone(dt.timedelta(hours=9))
PRIVACY = {"private": "🔒 비공개 (기본 · 스튜디오에서 확인 후 공개)",
           "scheduled": "⏰ 예약 공개 (정한 시각에 자동 공개)",
           "public": "🌐 바로 공개"}


# ─────────────────────────────────────────────────────────────────────────────
# 구글 계정 연결 — 구글이 앱 주소로 돌려보낸 순간 main.py 가 부른다
# ─────────────────────────────────────────────────────────────────────────────
def handle_connect_return(st, api_keys) -> bool:
    """주소에 ?code=…&state=yt_connect 가 붙어 돌아왔으면 토큰을 받아 보여 주고 True."""
    qp = st.query_params
    if qp.get("state") != YT.CONNECT_STATE:
        return False
    st.markdown("## 📤 유튜브 연결")
    if qp.get("error"):
        st.error(f"구글에서 연결을 취소했거나 거절했습니다: {qp.get('error')}")
    elif not qp.get("code"):
        st.error("구글이 승인 코드를 돌려주지 않았습니다. 다시 시도해 주세요.")
    elif not YT.can_connect(api_keys):
        st.error("Secrets 에 YOUTUBE_CLIENT_ID · YOUTUBE_CLIENT_SECRET · YOUTUBE_REDIRECT_URI 가 모두 있어야 합니다.")
    else:
        done = st.session_state.get("yt_token_result")
        if not done or done.get("code") != qp.get("code"):
            try:
                tok = YT.exchange_code(api_keys, qp.get("code"))
                done = {"code": qp.get("code"), "refresh": tok.get("refresh_token", ""), "error": ""}
            except Exception as e:
                done = {"code": qp.get("code"), "refresh": "", "error": str(e)}
            st.session_state.yt_token_result = done
        if done["error"]:
            st.error(done["error"])
            st.caption("승인 코드는 한 번만 쓸 수 있습니다. 화면을 새로 고쳤다면 아래 버튼으로 처음부터 다시 연결해 주세요.")
        elif not done["refresh"]:
            st.error("구글이 리프레시 토큰을 주지 않았습니다. myaccount.google.com → 보안 → 타사 앱 연결에서 이 앱을 지운 뒤 다시 연결해 주세요.")
        else:
            st.success("연결됐습니다. 마지막 한 단계만 남았습니다.")
            st.markdown("아래 줄을 **통째로 복사**해서 Streamlit 앱 → ⋮ → **Settings → Secrets** 맨 아래에 붙여 넣고 **Save** 를 누르세요. "
                        "앱이 다시 켜지면 각 편 화면에 '📤 유튜브에 올리기'가 열립니다.")
            st.code(f'YOUTUBE_REFRESH_TOKEN = "{done["refresh"]}"', language="toml")
            st.warning("이 값은 비밀번호와 같습니다. Secrets 말고 다른 곳(카톡·메모·깃허브)에는 붙여 넣지 마세요.")
    c1, c2 = st.columns(2)
    if YT.can_connect(api_keys):
        c1.link_button("🔁 구글 계정 다시 연결", YT.auth_link(api_keys), use_container_width=True)
    if c2.button("← 엔진 화면으로", use_container_width=True, key="yt_back"):
        st.query_params.clear()
        st.session_state.pop("yt_token_result", None)
        st.rerun()
    return True


# ─────────────────────────────────────────────────────────────────────────────
# 백그라운드 업로드 작업
# ─────────────────────────────────────────────────────────────────────────────
def _source_file(state: dict, keys: dict, item: dict, dest: str) -> tuple:
    """서버에 파일이 있으면 그대로, 없으면 R2 에서 디스크로 조각 단위로 받는다. (경로, 다 쓰면 지울지)"""
    if hz.usable(item.get("local", "")):
        return item["local"], False
    if item.get("r2_key") and hz._r2_ok(keys):
        from src import r2_store
        url = r2_store.download_link(keys, item["r2_key"])
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(dest + ".part", "wb") as f:
                for c in r.iter_content(chunk_size=4 * 1024 * 1024):
                    if c:
                        f.write(c)
        os.replace(dest + ".part", dest)
        return dest, True
    raise YT.YTError("파일을 찾지 못했습니다 (서버에도 R2 에도 없음).")


def _worker(job, state, keys, save_fn, plan: list, opts: dict):
    yt = state.setdefault("youtube", {})
    tmp_dir = os.path.join(state.get("project_dir") or "projects", "_yt_tmp")
    stop = lambda: job.get("stop")
    n = len(plan)
    for i, it in enumerate(plan):
        slot, label = it["slot"], it["label"]
        base = i / n

        def prog(done, total, _b=base, _l=label):
            job["pct"] = _b + (done / max(total, 1)) * 0.85 / n
            job["msg"] = f"{_l} 올리는 중 · {done / 1e6:.0f}/{total / 1e6:.0f}MB"

        job["msg"], job["pct"] = f"{label} 파일 준비 중", base
        path, temp = _source_file(state, keys, it["video"], os.path.join(tmp_dir, f"{slot}.mp4"))
        desc = it["description"]
        if it.get("short") and (yt.get("main") or {}).get("id"):
            main_url = YT.watch_url(yt["main"]["id"])
            if main_url not in desc:
                desc = f"本編はこちら → {main_url}\n\n" + desc
        meta = {"title": it["title"], "description": desc, "tags": it.get("tags") or [],
                "privacy": opts["privacy"], "publish_at": opts.get("publish_at", ""),
                "notify": opts.get("notify", True), "synthetic": True}
        try:
            vid = YT.upload_video(keys, path, meta, progress=prog, should_stop=stop)
        finally:
            if temp:
                try:
                    os.remove(path)
                except OSError:
                    pass
        rec = {"id": vid, "url": YT.watch_url(vid, it.get("short")), "studio": YT.studio_url(vid),
               "title": meta["title"], "privacy": "scheduled" if meta["publish_at"] else meta["privacy"],
               "publish_at": meta["publish_at"], "at": time.strftime("%Y-%m-%d %H:%M"), "notes": []}
        yt[slot] = rec
        hz._save(save_fn, state)

        # 섬네일 — 쇼츠는 유튜브 처리가 끝나야 넣을 수 있다 (2026-11-03 부터 쇼츠도 API 로 가능)
        if it.get("thumb"):
            job["pct"] = base + 0.88 / n
            try:
                if it.get("short"):
                    job["msg"] = f"{label} — 유튜브 처리 기다리는 중 (쇼츠 표지는 처리 뒤에 넣을 수 있음)"
                    st_ = YT.wait_processed(keys, vid, timeout=900, should_stop=stop,
                                            say=lambda m, _l=label: job.update(msg=f"{_l} — {m}"))
                    if st_ not in ("succeeded", "processed"):
                        raise YT.YTError(f"처리 상태가 '{st_ or '알 수 없음'}'이라 표지를 아직 못 넣었습니다")
                job["msg"] = f"{label} 섬네일 넣는 중"
                tpath, ttemp = _source_file(state, keys, it["thumb"], os.path.join(tmp_dir, f"{slot}_thumb.jpg"))
                try:
                    YT.set_thumbnail(keys, vid, tpath)
                finally:
                    if ttemp:
                        try:
                            os.remove(tpath)
                        except OSError:
                            pass
                rec["thumb"] = "ok"
            except Exception as e:
                rec["thumb"] = "fail"
                rec["notes"].append(f"섬네일 실패 — 스튜디오에서 직접 넣어 주세요: {str(e)[:200]}")
        # 재생목록
        if it.get("playlist_id"):
            job["msg"], job["pct"] = f"{label} 재생목록에 넣는 중", base + 0.95 / n
            try:
                YT.add_to_playlist(keys, it["playlist_id"], vid)
                rec["playlist"] = it.get("playlist_title", "ok")
            except Exception as e:
                rec["notes"].append(f"재생목록 실패 — 스튜디오에서 직접 넣어 주세요: {str(e)[:200]}")
        hz._save(save_fn, state)
    job["msg"], job["pct"] = "완료 — " + " · ".join(it["label"] for it in plan), 1.0


def start(state, keys, save_fn, plan, opts) -> bool:
    def save_both(s):
        s["saved_at"] = time.time()
        save_fn(s)
        try:
            from src import rodoku as R
            R.save_cloud(keys, s)
        except Exception as e:
            print(f"[youtube] R2 상태 저장 실패: {e}", flush=True)
    return hz._start(state["project_id"], "youtube", "유튜브 업로드", _worker, (state, keys, save_both, plan, opts))


# ─────────────────────────────────────────────────────────────────────────────
# 화면
# ─────────────────────────────────────────────────────────────────────────────
def _channel_info(st, keys):
    """채널 이름 + 재생목록 (30분 동안 기억 → 할당량을 아낀다)."""
    cache = st.session_state.setdefault("yt_channel_cache", {})
    if cache.get("at", 0) > time.time() - 1800 and cache.get("rt") == keys.get("YOUTUBE_REFRESH_TOKEN"):
        return cache
    ch = YT.my_channel(keys)
    pls = YT.my_playlists(keys)
    cache.clear()
    cache.update(at=time.time(), rt=keys.get("YOUTUBE_REFRESH_TOKEN"), channel=ch, playlists=pls)
    return cache


def _done_rows(st, yt: dict, items: list):
    for it in items:
        rec = yt.get(it["slot"]) or {}
        if not rec.get("id"):
            continue
        pv = {"private": "비공개", "public": "공개", "unlisted": "일부 공개"}.get(rec.get("privacy"), "")
        if rec.get("privacy") == "scheduled":
            pv = f"예약 공개 {rec.get('publish_at', '')[:16].replace('T', ' ')} (일본 시각)"
        extra = []
        if rec.get("thumb") == "ok":
            extra.append("섬네일 ✓")
        if rec.get("playlist"):
            extra.append(f"재생목록 ✓ {rec['playlist']}")
        st.markdown(f"✅ **{it['label']}** · {pv} · {rec.get('at', '')} · [보기]({rec['url']}) · [스튜디오]({rec['studio']})"
                    + (f"  \n<small>{' · '.join(extra)}</small>" if extra else ""), unsafe_allow_html=True)
        for nt in rec.get("notes") or []:
            st.caption("⚠️ " + nt)


def render_upload_box(st, manager, api_keys, state, items: list, wanted_playlist: str = ""):
    """items: [{"slot","label","video","thumb","title","description","tags","short"}] — 올릴 수 있는 것만."""
    from src.hasira_page import _job_panel
    if not items:
        return
    pid = state["project_id"]
    yt = state.get("youtube") or {}
    with st.container(border=True):
        st.markdown("**📤 유튜브에 올리기**")
        if not YT.configured(api_keys):
            if YT.can_connect(api_keys):
                st.caption("처음 한 번만: 아래 버튼으로 SceneStory 채널을 가진 구글 계정을 연결하면, "
                           "돌아온 화면에 나오는 한 줄을 Secrets 에 붙여 넣으면 끝입니다.")
                st.link_button("🔗 구글 계정 연결하기", YT.auth_link(api_keys), use_container_width=True)
            else:
                st.caption("아직 유튜브 연결 설정이 없습니다. 저장소의 docs/YOUTUBE_UPLOAD_SETUP.md 순서대로 "
                           "구글 클라우드에서 만든 값 3개(YOUTUBE_CLIENT_ID · YOUTUBE_CLIENT_SECRET · YOUTUBE_REDIRECT_URI)를 "
                           "Secrets 에 넣으면 여기에 '구글 계정 연결하기' 버튼이 나옵니다.")
            return

        _job_panel(st, state, "youtube", kinds=("youtube",))
        _done_rows(st, yt, items)
        running = hz.is_running(pid)

        try:
            info = _channel_info(st, api_keys)
        except Exception as e:
            st.error(f"유튜브 채널을 불러오지 못했습니다: {e}")
            return
        st.caption(f"올릴 채널: **{info['channel']['title']}**")

        left = [it for it in items if not (yt.get(it["slot"]) or {}).get("id")]
        again = st.checkbox("이미 올린 것도 다시 올리기 (같은 영상이 하나 더 생깁니다)", key=f"yt_again_{pid}") if len(left) < len(items) else False
        pickable = items if again else left
        if not pickable:
            st.caption("이 편의 본편·쇼츠를 모두 올렸습니다. 쇼츠 '관련 동영상'과 고정 댓글은 스튜디오에서 직접 해 주세요.")
            return

        picked = []
        for it in pickable:
            default = it["slot"] in ("main", "short1")          # 하루 본편 1 + 쇼츠 1
            if st.checkbox(it["label"], value=default, key=f"yt_pick_{pid}_{it['slot']}"):
                picked.append(it)

        pv = st.radio("공개 설정", list(PRIVACY), format_func=PRIVACY.get, key=f"yt_pv_{pid}")
        publish_at, too_soon = "", False
        if pv == "scheduled":
            now = dt.datetime.now(JST)
            c1, c2 = st.columns(2)
            d = c1.date_input("공개 날짜 (일본 시각)", value=(now + dt.timedelta(days=1)).date(), key=f"yt_d_{pid}")
            t = c2.time_input("공개 시각 (일본 시각 = 한국 시각)", value=dt.time(19, 0), step=900, key=f"yt_t_{pid}")
            when = dt.datetime.combine(d, t, tzinfo=JST)
            too_soon = when <= now + dt.timedelta(minutes=15)
            if too_soon:
                st.warning("예약 시각은 지금보다 15분 이상 뒤로 잡아 주세요 (지난 시각이면 유튜브가 바로 공개합니다).")
            publish_at = when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")

        pls = info["playlists"]
        opts_pl = [""] + [p["id"] for p in pls]
        names = {"": "(재생목록에 넣지 않음)", **{p["id"]: p["title"] for p in pls}}
        guess = YT.guess_playlist(pls, wanted_playlist)
        pl = st.selectbox("본편 재생목록" + (f" — 엔진 추천: {wanted_playlist}" if wanted_playlist else ""), opts_pl,
                          index=opts_pl.index(guess) if guess in opts_pl else 0, format_func=names.get, key=f"yt_pl_{pid}")
        short_pl = st.checkbox("쇼츠도 같은 재생목록에 넣기", value=False, key=f"yt_spl_{pid}") \
            if any(it.get("short") for it in picked) else False
        notify = st.checkbox("구독자에게 알림 보내기", value=True, key=f"yt_nt_{pid}")

        st.caption("본편이 먼저 올라가고, 쇼츠 설명란 첫 줄에 본편 주소가 들어갑니다. "
                   "'변경되거나 합성된 콘텐츠: 예', '아동용 아님', 카테고리 '엔터테인먼트', 언어 '일본어'는 자동으로 들어갑니다.")
        if st.button("📤 유튜브에 올리기", type="primary", use_container_width=True, key=f"yt_go_{pid}",
                     disabled=running or not picked or too_soon):
            plan = []
            for it in sorted(picked, key=lambda x: (x["slot"] != "main", x["slot"])):
                use_pl = pl if (not it.get("short") or short_pl) else ""
                plan.append({**it, "playlist_id": use_pl, "playlist_title": names.get(use_pl, "")})
            opts = {"privacy": "private" if pv == "scheduled" else pv, "publish_at": publish_at, "notify": notify}
            if start(state, api_keys, manager.save_state, plan, opts):
                st.rerun()
            else:
                st.warning("다른 작업이 진행 중입니다. 끝난 뒤 다시 눌러 주세요.")
        if running:
            st.caption("⏳ 다른 작업이 끝나면 버튼이 풀립니다.")
        st.caption("올린 뒤 스튜디오에서 직접: 쇼츠 → 관련 동영상에 본편 선택(API 로는 지정할 수 없음) · 고정 댓글 달고 고정 · 본편 종료 화면.")


def rodoku_items(state: dict) -> list:
    """朗読ドラマ 한 편에서 올릴 수 있는 것들."""
    pack = state.get("upload_pack") or {}
    fin = state.get("final") or {}
    out = []
    if fin.get("seconds") and (fin.get("local") or fin.get("r2_key")):
        thumbs = state.get("thumbnails") or ([state["thumbnail"]] if (state.get("thumbnail") or {}).get("local") else [])
        th = next((t for t in thumbs if (t.get("local") or t.get("r2_key")) and not t.get("error")), None)
        out.append({"slot": "main", "label": "본편 (16:9)", "video": fin, "thumb": th,
                    "title": pack.get("title") or (state.get("plan") or {}).get("title_ja", ""),
                    "description": pack.get("full_description", ""), "tags": pack.get("tags", []), "short": False})
    shorts = [state.get("trailer") or {}] + list(state.get("trailers") or [])
    for k, it in enumerate(shorts):
        if it.get("error") or not (it.get("local") or it.get("r2_key")):
            continue
        cv = it.get("cover") or {}
        out.append({"slot": f"short{k + 1}", "label": f"예고 쇼츠 {k + 1} (9:16)", "video": it,
                    "thumb": cv if (cv.get("local") or cv.get("r2_key")) and not cv.get("error") else None,
                    "title": it.get("shorts_title") or pack.get("title", ""),
                    "description": it.get("description", ""),
                    "tags": list(pack.get("tags", [])) + ["shorts"], "short": True})
    return out


def comp_items(state: dict) -> list:
    """모음편 (본편만)."""
    pack = state.get("upload_pack") or {}
    fin = state.get("final") or {}
    if not (fin.get("seconds") and (fin.get("local") or fin.get("r2_key"))):
        return []
    th = state.get("thumbnail") or {}
    return [{"slot": "main", "label": "모음편 (16:9)", "video": fin,
             "thumb": th if (th.get("local") or th.get("r2_key")) else None,
             "title": pack.get("title") or state.get("title", ""), "description": pack.get("full_description", ""),
             "tags": pack.get("tags", []), "short": False}]
