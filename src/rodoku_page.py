# src/rodoku_page.py
# SceneStory 朗読ドラマ 화면 — 버튼 한 번으로 자동 제작, 작가는 확인 후 업로드만.

import os

from src import hasira as hz
from src import rodoku as R
from src.hasira_page import _job_panel
from src.naming import out_name

NEED_KEYS = ["ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY", "REPLICATE_API_TOKEN"]


def render_new(st, manager, api_keys):
    st.markdown(
        "**📖 朗読ドラマ 자동 제작** — 일본 YouTube 검색어(시니어 연애·인생)를 조회해 소재를 고르고, "
        "오리지널 단편을 일본어로 써서 낭독·그림·16:9 영상·예고 쇼츠·섬네일·업로드 정보까지 만듭니다. "
        "작가님은 완성본을 확인하고 올리기만 하면 됩니다."
    )
    c1, c2 = st.columns([2, 3])
    with c1:
        minutes = st.radio("길이", list(R.LENGTHS), format_func=lambda k: R.LENGTHS[k]["label"],
                           index=list(R.LENGTHS).index(R.DEFAULT_MIN), horizontal=True, key="rd_minutes")
    with c2:
        st.caption("걸리는 시간 약 15~25분 (집필·낭독·그림·합성). 화면을 닫아도 서버에서 계속 진행됩니다. "
                   "비용: Claude 집필 + ElevenLabs 일본어 낭독(약 4천~5천 자) + Replicate 그림 5~6장 + "
                   "이 편 전용 배경음악 2곡(반전 전·후 각 3분, 음악 약 6분).")
    n_shorts = st.radio("예고 쇼츠 개수", [1, 2, 3], index=[1, 2, 3].index(R.DEFAULT_SHORTS), horizontal=True, key="rd_nshorts",
                        format_func=lambda n: {1: "1개 — 60초에 완결되는 한 편 (첫 한 방 → 몰아붙임 → 정체 공개 → 마지막 한마디 · 기본)",
                                               2: "2개 — 서로 다른 장면으로 완결되는 60초 두 편", 3: "3개 (완결 60초 + 예고 2개)"}[n])
    n_scenes = st.radio("장마다 그림 수", [3, 1], index=[3, 1].index(R.DEFAULT_SCENES), horizontal=True, key="rd_nscenes",
                        format_func=lambda n: {3: "3장 (약 1분마다 장면이 바뀜 · 기본)", 1: "1장 (예전 방식 · 빠르고 싸게)"}[n])
    group = st.radio("이번 편 종류", ["", "naku", "koi", "suka", "natsu"], horizontal=True, key="rd_group",
                     format_func=lambda g: {"": "자동 (약 3편에 1편 통쾌편)", "naku": "감동편", "koi": "사랑편",
                                            "suka": "통쾌편 (スカッと)", "natsu": "추억편"}[g])
    ambience_on = st.toggle("🌧 장면 소리 (빗소리·건널목·매미·파도 등을 낭독 밑에 작게)", value=True, key="rd_amb")
    subs_on = st.toggle("💬 본문 자막 (낭독을 화면 아래에 자막으로 · 소리 끄고 보는 분·귀가 어두운 분용)", value=True, key="rd_subs",
                        help="낭독 타이밍에 맞춘 자막을 화면에 입힙니다. 합성 시간이 몇 분 늘어납니다.")
    motion_on = st.toggle("🎞 움직이는 그림 (장마다 MiniMax 6초 클립 → 초당 7.5장 손그림 애니메이션 느낌으로 반복)",
                          value=True, key="rd_motion",
                          help="끄면 그림을 천천히 확대·축소(Ken Burns)만 합니다. 켜면 Replicate 영상 비용이 장 수만큼 추가되고 "
                               "제작 시간이 10~20분 늘어납니다. 실패한 장은 자동으로 Ken Burns 로 대신합니다.")
    motion_all = st.toggle("🎞 모든 장면을 움직이기 (끄면 장마다 대표 장면 1컷만 움직이고, 나머지는 천천히 흐르는 화면 · 약 1/3 비용)",
                           value=False, key="rd_motion_all", disabled=not motion_on)
    miss = [k for k in NEED_KEYS if not str(api_keys.get(k, "")).strip()]
    if miss:
        st.error("Secrets 에 없는 키: " + ", ".join(miss))
    if st.button("🤖 자동 제작 시작", type="primary", use_container_width=True, disabled=bool(miss), key="rd_start"):
        state = manager.create_new_project(chapter="朗読ドラマ", topic="朗読ドラマ 자동", channel="scenestory")
        state.update(mode="rodoku", minutes=int(minutes), title="朗読ドラマ (자동 제작 중)", stage="queued",
                     motion_on=bool(motion_on), motion_all=bool(motion_all), n_shorts=int(n_shorts), n_scenes=int(n_scenes),
                     ambience_on=bool(ambience_on), subs_on=bool(subs_on), group=group)
        manager.save_state(state)
        made = [p["title"] for p in manager.list_projects() if p.get("channel") == "scenestory"]
        R.start_auto(state, api_keys, manager.save_state, made)
        st.session_state.current_project = state
        st.rerun()
    _recover(st, manager, api_keys)
    _cast_settings(st, api_keys)
    _viral_box(st, api_keys)
    _comp_new(st, manager, api_keys)
    with st.expander("지금 일본에서 찾는 검색어 미리 보기 (선택)"):
        if st.button("🔎 검색어 조회", key="rd_peek"):
            with st.spinner("일본 YouTube 자동완성 조회 중…"):
                st.session_state["_rd_peek"] = R.collect_trends()
        pk = st.session_state.get("_rd_peek")
        if pk:
            st.caption("씨앗: " + ", ".join(pk["seeds"]))
            st.write(" · ".join(pk["queries"]) or "받아온 검색어가 없습니다.")


def _viral_box(st, api_keys):
    """🔥 지금 터진 시니어 낭독 영상 — 키 확인·결과 미리 보기 (새 편은 설계 단계에서 자동으로 참고)."""
    with st.expander("🔥 지금 터진 시니어 낭독 영상 (YouTube 검색)"):
        key = api_keys.get("YOUTUBE_API_KEY", "")
        if not key:
            st.caption("Secrets 에 YOUTUBE_API_KEY 를 넣으면, 새 편 설계 때 '지금 터진 영상'의 제목 패턴을 참고합니다.")
            return
        st.caption("최근 14일 · 일본 · 조회수 ÷ 채널 구독자(최소 500)로 '채널 규모에 비해 터진' 순. 새 편 설계 때 자동으로 참고합니다. "
                   "한 번 검색에 YouTube 할당량 약 600단위(하루 10,000).")
        if st.button("지금 검색해 보기", key="rd_viral_btn"):
            try:
                from src import viral as V
                with st.spinner("검색 중…"):
                    st.session_state["rd_viral"] = V.find(key)
            except Exception as e:
                st.session_state["rd_viral"] = []
                st.error(f"검색 실패: {e}")
        items = st.session_state.get("rd_viral") or []
        for v in items:
            tag = "쇼츠" if v.get("short") else "본편"
            st.markdown(f"**{v['score']}배** · {tag} · [{v['title']}]({v['url']})  \n"
                        f"<span style='color:#888'>{v['channel']} · 조회 {v.get('views', 0):,} · 구독 {v['subs']:,} · {v['published']}</span>",
                        unsafe_allow_html=True)


def _cast_settings(st, api_keys):
    """🎙 배역 목소리 — 「」 대사를 인물 목소리로. 비워 두면 낭독자 한 명이 전부 읽는다."""
    with st.expander("🎙 배역 목소리 (대사를 인물 목소리로 · 선택)"):
        st.caption("ElevenLabs → Voices → Voice Library 에서 언어를 Japanese 로 거른 뒤 마음에 드는 목소리의 Voice ID 를 복사해 넣으세요. "
                   "기본으로 주인공 Ado · 상대역 Makoto(현재) · Takayuki Ito(회상) · 젊은 여성 Kiyomi 가 들어 있습니다. 바꾸려면 Voice ID 를 넣고 '저장'하면 다음 편부터 적용됩니다.")
        if "_rd_voices" not in st.session_state:
            st.session_state["_rd_voices"] = R.load_voices(api_keys)
        cur = st.session_state["_rd_voices"]
        for role, label in R.CAST_ROLES.items():
            c1, c2 = st.columns([3, 1])
            cur[role] = c1.text_input(label, value=cur.get(role, ""), key=f"rdv_{role}", placeholder="Voice ID")
            if c2.button("▶ 들어 보기", key=f"rdv_test_{role}", disabled=not cur[role], use_container_width=True):
                from src import voice_test
                with st.spinner("목소리 만드는 중…"):
                    rep = voice_test.test_voice(api_keys.get("ELEVENLABS_API_KEY", ""), cur[role], R.CAST_SAMPLE[role])
                if rep.get("ok"):
                    st.session_state[f"_rdv_audio_{role}"] = rep["audio"]
                else:
                    st.error(f"실패: {rep.get('error', '')[:200]}")
            if st.session_state.get(f"_rdv_audio_{role}"):
                st.audio(st.session_state[f"_rdv_audio_{role}"], format="audio/mp3")
        if st.button("💾 배역 목소리 저장", key="rdv_save"):
            R.save_voices(api_keys, cur)
            st.success("저장했습니다. 다음 편부터 대사를 이 목소리로 읽습니다.")


def _comp_new(st, manager, api_keys):
    """📚 모음편 (약 1시간) — 이미 만든 본편 3~4편을 이어 붙인다."""
    from src import rodoku_comp as C
    with st.expander("📚 모음편 만들기 (본편 3~4편 → 약 1시간) · 본편 시청 시간 늘리기"):
        st.caption("이미 만든 편을 이어 붙여 한 편으로 냅니다. 새로 만드는 비용은 섬네일·업로드 정보뿐입니다. "
                   "본편 파일이 지워졌으면 R2 의 본편 → R2 의 재료로 다시 합성 → 직접 올린 mp4 순서로 찾습니다.")
        if st.button("편 목록 불러오기", key="rdc_load"):
            with st.spinner("서버·R2 에서 완성된 편을 찾는 중…"):
                st.session_state["_rdc_eps"] = C.episodes(manager, api_keys)
        eps = st.session_state.get("_rdc_eps")
        if eps is None:
            return
        if not eps:
            st.info("완성된 朗読ドラマ 편을 찾지 못했습니다.")
            return
        ups = st.session_state.setdefault("_rdc_uploads", {})
        picked = []
        for ep in eps:
            pid = ep["project_id"]
            plan = ep.get("plan") or {}
            src = C.source_of(api_keys, ep, ups)
            c1, c2 = st.columns([3, 2])
            on = c1.checkbox(f"{plan.get('title_ja', pid)} · {hz.fmt_time((ep.get('final') or {}).get('seconds', 0), True)}",
                             key=f"rdc_pick_{pid}", value=False)
            c2.caption(("✅ " if src != "none" else "⚠️ ") + C.SOURCE_LABEL[src])
            if src == "none":
                up = st.file_uploader(f"『{plan.get('title_ja', pid)}』 본편 mp4 올리기", type=["mp4"], key=f"rdc_up_{pid}")
                if up is not None:
                    d = os.path.join("projects", "_uploads")
                    os.makedirs(d, exist_ok=True)
                    path = os.path.join(d, f"{pid}.mp4")
                    with open(path, "wb") as f:
                        f.write(up.getbuffer())
                    ups[pid] = path
                    st.rerun()
            if on:
                picked.append(ep)
        n_ok = sum(1 for ep in picked if C.source_of(api_keys, ep, ups) != "none")
        tot = sum((ep.get("final") or {}).get("seconds", 0) for ep in picked)
        st.caption(f"고른 편 {len(picked)}개 · 사용 가능 {n_ok}개 · 합계 약 {hz.fmt_time(tot, True)} (편마다 제목 카드 5초 추가)")
        if st.button("📚 모음편 만들기", type="primary", disabled=n_ok < 2, key="rdc_start", use_container_width=True):
            state = manager.create_new_project(chapter="朗読ドラマ", topic="모음편", channel="scenestory")
            state.update(mode="rodoku_comp", title="모음편 (만드는 중)", stage="queued", uploads=dict(ups),
                         comp={"episodes": [{"pid": ep["project_id"], "title": (ep.get("plan") or {}).get("title_ja", ""),
                                             "state": ep} for ep in sorted(picked, key=lambda s: s["project_id"])]})
            manager.save_state(state)
            C.start(state, api_keys, manager.save_state)
            st.session_state.current_project = state
            st.rerun()


def render_comp_project(st, manager, api_keys, show_banner):
    from src import rodoku_comp as C
    show_banner("scenestory")
    state = st.session_state.current_project
    pid = state["project_id"]
    st.markdown(f"### 📚 {state.get('title', '모음편')}")
    st.caption("수록: " + " / ".join(e["title"] for e in (state.get("comp") or {}).get("episodes", [])))
    _job_panel(st, state, "top")
    fin = state.get("final") or {}
    if not fin.get("seconds") and not hz.is_running(pid):
        if st.button("▶ 다시 만들기", type="primary", key="rdc_retry"):
            C.start(state, api_keys, manager.save_state)
            st.rerun()
    if fin.get("seconds"):
        with st.container(border=True):
            st.markdown(f"**모음편 (16:9)** · {hz.fmt_time(fin['seconds'], True)} · {fin.get('bytes', 0) / 1e6:.0f}MB")
            for sk in fin.get("skipped") or []:
                st.warning("건너뛴 편 · " + sk)
            _dl(st, api_keys, fin, "⬇ 모음편 내려받기", "rdc_fin", "video/mp4", out_name(state, "compilation", "mp4"))
            th = state.get("thumbnail") or {}
            if hz.usable(th.get("local", "")):
                st.image(th["local"], caption="섬네일 1280×720", use_container_width=True)
                _dl(st, api_keys, th, "⬇ 섬네일 내려받기", "rdc_th", "image/jpeg", out_name(state, "thumbnail", "jpg"))
    pack = state.get("upload_pack")
    if pack:
        with st.container(border=True):
            st.markdown("**업로드 정보 (일본어)**")
            for lab, key in (("제목", "title"), ("설명", "full_description"), ("고정 댓글", "pinned_comment")):
                st.markdown(lab)
                st.code(pack.get(key, ""), language=None)
            st.markdown("태그")
            st.code(", ".join(pack.get("tags", [])), language=None)
            if pack.get("cover_text"):
                st.markdown("썸네일 문구 제안 (결과를 숫자로)")
                st.code(pack["cover_text"], language=None)
            st.markdown("재생목록")
            st.code(pack.get("playlist") or R.playlist_for(state.get("plan") or {}), language=None)
    if fin.get("seconds") and pack:
        from src import youtube_page
        youtube_page.render_upload_box(st, manager, api_keys, state, youtube_page.comp_items(state),
                                       pack.get("playlist") or "")


def _recover(st, manager, api_keys):
    """서버 재시작으로 목록에서 사라진 작업을 R2 에 남은 상태로 되살린다."""
    idx = R.cloud_index(api_keys)
    if not idx:
        return
    local = {p.get("id") for p in manager.list_projects()}
    lost = [(pid, row) for pid, row in sorted(idx.items(), reverse=True)
            if pid not in local and not row.get("purged")][:8]
    if not lost:
        return
    with st.container(border=True):
        st.markdown("**↩ 서버 재시작으로 목록에서 사라진 작업** — 클라우드(R2)에 저장된 진행 상태로 되살립니다. "
                    "끝난 단계(원고·그림·낭독 등)는 다시 만들지 않습니다.")
        st.caption("🗑 영구 삭제: 업로드까지 끝난 편을 이 목록에서 빼고, R2 의 영상·음성·그림 파일을 지웁니다. "
                   "작은 설계 기록만 남아 다음 편이 같은 이야기·지역을 되풀이하지 않게 합니다. 되돌릴 수 없습니다.")
        done = [(pid, row) for pid, row in idx.items()
                if pid not in local and not row.get("purged") and row.get("stage") == "done"]
        if len(done) > 1:
            if st.button(f"🗑 완성된 편 {len(done)}개 모두 영구 삭제", key="rd_del_all", use_container_width=True):
                st.session_state["rd_del_all_ask"] = True
            if st.session_state.get("rd_del_all_ask"):
                w1, w2 = st.columns([3, 1])
                w1.warning(f"완성(done)된 {len(done)}편의 R2 파일을 모두 지웁니다. 되돌릴 수 없습니다.")
                if w2.button("정말 모두 삭제", key="rd_del_all_ok", type="primary", use_container_width=True):
                    total, bad = 0, []
                    for pid, row in done:
                        try:
                            total += R.purge_cloud(api_keys, pid)
                        except Exception as e:
                            bad.append(f"{row.get('title', pid)}: {e}")
                    st.session_state.pop("rd_del_all_ask", None)
                    if bad:
                        st.error("일부 실패 — " + " / ".join(bad))
                        return
                    st.toast(f"{len(done)}편 정리 완료 (파일 {total}개 삭제)")
                    st.rerun()
        for pid, row in lost:
            c1, c2, c3 = st.columns([3, 1, 1])
            c1.caption(f"{row.get('title', '')} · 마지막 단계: {dict(R.STAGES).get(row.get('stage', ''), row.get('stage', ''))} · {row.get('at', '')}")
            if c3.button("🗑 영구 삭제", key=f"rd_del_{pid}", use_container_width=True):
                st.session_state[f"rd_del_ask_{pid}"] = True
            if st.session_state.get(f"rd_del_ask_{pid}"):
                w1, w2 = st.columns([3, 1])
                w1.warning(f"『{row.get('title', '')}』의 R2 파일을 지웁니다. 되돌릴 수 없습니다.")
                if w2.button("정말 삭제", key=f"rd_del_ok_{pid}", type="primary", use_container_width=True):
                    try:
                        n = R.purge_cloud(api_keys, pid)
                        st.session_state.pop(f"rd_del_ask_{pid}", None)
                        st.toast(f"『{row.get('title', '')}』 정리 완료 (파일 {n}개 삭제)")
                    except Exception as e:
                        st.error(f"삭제 실패: {e}")
                        return
                    st.rerun()
            if c2.button("되살리기", key=f"rd_rec_{pid}", use_container_width=True):
                state = R.cloud_state(api_keys, pid)
                if not state:
                    st.error("R2 에서 상태를 찾지 못했습니다.")
                    return
                manager.save_state(state)
                st.session_state.current_project = state
                st.rerun()


def _src(keys, item, dest):
    """화면 미리보기용 주소. R2 에 있으면 서명 링크를 그대로 브라우저에 넘긴다(서버가 파일을 메모리에 올리지 않음).
    2026-12-11 메모리 한도 초과 → 그림·영상·소리를 서버에서 읽어 보내던 것을 R2 직접 재생으로 바꿈. R2 에 없을 때만 서버 파일."""
    item = item or {}
    if item.get("r2_key") and hz._r2_ok(keys):
        try:
            from src import r2_store
            return r2_store.download_link(keys, item["r2_key"])
        except Exception:
            pass
    return item["local"] if hz.usable(item.get("local", "")) else ""


def _dl(st, keys, item, label, key, mime, filename=""):
    link = R.link(keys, item, filename)
    if link:
        st.link_button(label + " (R2 · 7일)", link, use_container_width=True)
    elif hz.usable(item.get("local", "")) and os.path.getsize(item["local"]) < 40_000_000:   # 큰 영상을 서버 메모리에 통째로 올리지 않게 (R2 링크가 없을 때만 쓰임)
        with open(item["local"], "rb") as f:
            st.download_button(label, f.read(), file_name=filename or os.path.basename(item["local"]), mime=mime, key=key,
                               use_container_width=True)


def _cloud_files(st, api_keys, pid):
    """R2 에 올라가 있는 이 편의 완성 파일(본편·쇼츠·섬네일·자막)을 바로 받는 곳.
    진행 기록이 사라져도 파일은 R2 에 남아 있으므로 여기서 꺼낼 수 있다 (2026-11-08 저장 실패 사고 대비)."""
    if not hz._r2_ok(api_keys):
        return
    with st.expander("☁️ 클라우드(R2)에 있는 완성 파일 받기"):
        if not st.button("파일 목록 불러오기", key=f"rd_cf_{pid}"):
            st.caption("본편 영상·예고 쇼츠·쇼츠 표지·섬네일·자막 파일을 시간순으로 보여 줍니다. 진행 기록에 없는 파일도 나옵니다.")
            return
        from src import r2_store
        try:
            items = r2_store.list_prefix(api_keys, f"scenestory/{pid}/")
        except Exception as e:
            st.error(f"목록 실패: {e}")
            return
        def want(k):
            n = k.rsplit("/", 1)[-1]
            return (n.endswith(".mp4") and ("_main" in n or n.startswith("trailer") or n.startswith("SceneStory_"))) \
                or n.startswith("thumbnail_") \
                or n.endswith("_cover.jpg") or n.endswith("_face.jpg") or n.endswith(".srt")
        rows = [it for it in items if want(it["key"])]
        if not rows:
            st.caption("완성 파일이 아직 없습니다.")
        for it in rows:
            n = it["key"].rsplit("/", 1)[-1]
            try:
                url = r2_store.download_link(api_keys, it["key"], filename=n)
            except Exception:
                url = ""
            st.markdown(f"- {it['at']} · [{n}]({url}) · {it['size'] / 1e6:.1f}MB" if url else f"- {it['at']} · {n}")


def render_project(st, manager, api_keys, show_banner):
    show_banner("scenestory")
    state = st.session_state.current_project
    pid = state["project_id"]
    plan = state.get("plan") or {}
    running = hz.is_running(pid)

    st.markdown(f"### {plan.get('title_ja') or state.get('title', '')}")
    if plan.get("title_ko"):
        st.caption(f"{plan['title_ko']} · {plan.get('logline_ko', '')}")
    _job_panel(st, state, "top")
    _cloud_files(st, api_keys, pid)

    # 단계 표시
    cur = state.get("stage", "")
    keys_order = [k for k, _ in R.STAGES]
    done_idx = len(keys_order) if cur == "done" else (keys_order.index(cur) if cur in keys_order else -1)
    st.markdown("  ".join(("✅ " if i < done_idx else ("⏳ " if i == done_idx and running else "▫️ ")) + lab
                          for i, (_, lab) in enumerate(R.STAGES)))
    if cur != "done" and not running:
        b1, b2 = st.columns(2)
        with b1:
            if st.button("▶ 이어서 만들기 (끝난 단계는 건너뜀)", type="primary", use_container_width=True, key="rd_resume"):
                made = [p["title"] for p in manager.list_projects() if p.get("channel") == "scenestory"
                        and p.get("id") != pid]
                R.start_auto(state, api_keys, manager.save_state, made)
                st.rerun()
        with b2:
            if st.button("🗑 이 편 그만두기 (자동으로 다시 만들지 않음)", use_container_width=True, key="rd_abandon"):
                state["stage"], state["user_stopped"], state["status"] = "abandoned", True, "그만둠"
                manager.save_state(state)
                R.save_cloud(api_keys, state)
                st.session_state.current_project = None
                st.rerun()
            st.caption("이야기가 마음에 안 들면 그만두고 새 편을 만드세요. 오류로 멈춘 편은 '이어서 만들기'.")
    chs0 = state.get("chapters") or []
    if not running and any((c.get("image") or {}).get("local") or (c.get("image") or {}).get("r2_key") for c in chs0):
        with st.expander("🎨 그림만 새 그림체로 다시 그리기"):
            st.caption("장별 그림을 지우고 새로 그립니다. 원고·낭독·배경음악은 그대로 두고, 합성·예고편·섬네일은 새 그림으로 다시 만듭니다. "
                       f"그림(GPT Image 2 키가 있으면 GPT, 없으면 Replicate)과 움직임 영상 비용이 다시 듭니다. 업로드 문구도 새로 만들어집니다.")
            if st.button("그림 다시 그리고 이어서 만들기", key="rd_redraw", use_container_width=True):
                for c in chs0:
                    c["image"] = {}
                    c["motion"] = {}
                    for sc in c.get("extra") or []:
                        sc["image"], sc["motion"] = {}, {}
                for k in ("final", "trailer", "trailers", "thumbnail", "thumbnails", "upload_pack", "thumb_v2_error",
                          "gpt_no_credit", "gpt_image_error", "gpt_image_fail_count", "flux_used"):   # 잔액 없음 기록도 지움
                    state.pop(k, None)
                state["stage"] = "images"
                import shutil
                shutil.rmtree(os.path.dirname(R.pf(state, "work", "x")), ignore_errors=True)   # 예전 그림의 화면 루프
                manager.save_state(state)
                made = [p["title"] for p in manager.list_projects() if p.get("channel") == "scenestory"
                        and p.get("id") != pid]
                R.start_auto(state, api_keys, manager.save_state, made)
                st.rerun()

    tr = state.get("trend") or {}
    if plan:
        with st.container(border=True):
            st.markdown("**소재 · 설계**")
            if plan.get("kind"):
                st.markdown(f"이야기 종류 · **{plan['kind']}** (최근 6편과 겹치지 않게 엔진이 고름)")
            st.markdown(f"고른 검색어 · `{plan.get('picked_query', '')}` — {plan.get('why_ko', '')}")
            if tr.get("queries"):
                st.caption("조회한 검색어 · " + " · ".join(tr["queries"][:20]) + (" (기본 검색어 사용)" if tr.get("fallback") else ""))
            stg = plan.get("setting") or {}
            st.markdown(f"무대 · {stg.get('place', '')} / {stg.get('time', '')} · 소품 · {stg.get('object', '')}")
            for ch in plan.get("characters") or []:
                st.caption(f"{ch.get('name', '')} ({ch.get('age', '')}) · {ch.get('role', '')} · 비밀: {ch.get('secret', '')}")
            yw = plan.get("young_woman") or {}
            if yw.get("role"):
                st.caption(f"젊은 여성 · {yw.get('name', '')} ({yw.get('age', '')}) · {yw.get('role', '')} · {yw.get('look_en', '')}")
            if plan.get("turn"):
                st.caption(f"반전 · {plan['turn']}")

    chs = state.get("chapters") or []
    if chs:
        with st.container(border=True):
            st.markdown(f"**원고** · {state.get('manuscript_chars', 0)}자")
            sd = state.get("seed") or {}
            if sd.get("title_ja"):
                st.caption(f"편집 회의 · 후보 3개 중 『{sd.get('title_ja', '')}』({sd.get('lane', '')}) 선택 · "
                           f"미끼 {sd.get('hook_score', 0)}/50 · 이야기 핵심 {sd.get('core_score', 0)}/50"
                           + (f" · 보강: {str(sd['weak'])[:80]}" if sd.get("weak") else ""))
            ed = state.get("edit") or {}
            if ed.get("scores"):
                names = {"agency": "주인공 행동", "confront": "마주 보고 말하기", "use": "숨은 카드 쓰기", "start": "새 출발 한 걸음", "payoff": "복선 회수", "temperature": "감정 온도차", "promise": "장르 약속",
                         "questions": "장별 질문", "reality": "현실성", "dialogue": "대사", "opening": "첫 장면"}
                st.caption("완성도 채점 · " + " · ".join(f"{names.get(k, k)} {v}" for k, v in ed["scores"].items()))
            if ed.get("overall") or ed.get("fix"):
                st.caption("편집자 검토 · " + ed.get("overall", "") + "".join(
                    f" / 第{f.get('no')}章 다시 씀: {f.get('note', '')[:80]}" for f in ed.get("fix", []) if f.get("done")))
            for c in chs:
                lab = f"第{c['no']}章 「{c.get('title_ja', '')}」 · {c.get('beat_ko', '')}"
                with st.expander(lab + (f" · {c.get('chars', 0)}자" if c.get("text") else " · 아직")):
                    img = _src(api_keys, c.get("image") or {}, R.pf(state, f"ch{c['no']:02d}.jpg")) if c.get("image") else ""
                    if img:
                        st.image(img, use_container_width=True)
                        rv = (c.get("image") or {}).get("review") or {}
                        if rv.get("problems"):
                            st.caption(f"그림 검수 ({c['image'].get('tries', 1)}장 중 가장 나은 것) · 남은 문제: " + " / ".join(rv["problems"]))
                        elif rv:
                            st.caption(f"그림 검수 통과 · {c['image'].get('tries', 1)}장째" + (" (검수 건너뜀)" if rv.get("skipped") else ""))
                    mo = c.get("motion") or {}
                    if mo.get("error"):
                        st.caption(f"움직임 실패 → Ken Burns 로 대신: {mo['error'][:150]}")
                    elif mo.get("local") or mo.get("r2_key"):
                        mv = _src(api_keys, mo, R.pf(state, f"ch{c['no']:02d}_motion.mp4"))
                        if mv:
                            st.video(mv)
                            st.caption("움직임 원본 6초 (합성 때 초당 7.5장으로 줄여 앞뒤로 반복)")
                    extra = [sc for sc in (c.get("extra") or []) if (sc.get("image") or {}).get("local") or (sc.get("image") or {}).get("r2_key")]
                    if extra:
                        cols = st.columns(len(extra))
                        for k, (col, sc) in enumerate(zip(cols, extra), start=2):
                            el = _src(api_keys, sc["image"], R.pf(state, f"ch{c['no']:02d}_s{k}.jpg"))
                            if el:
                                col.image(el, caption=f"장면 {k}", use_container_width=True)
                    if c.get("text"):
                        st.text(c["text"])
                    au = c.get("audio") or {}
                    au_src = _src(api_keys, au, "") if (au.get("local") or au.get("r2_key")) else ""
                    if au_src:
                        st.audio(au_src)
                        st.caption(f"낭독 {au.get('seconds', 0)}초 · {au.get('model', '')}")

    bgm = state.get("bgm") or {}
    if bgm:
        with st.container(border=True):
            st.markdown(f"**배경음악 (이 편 전용)** · 第{plan.get('turn_chapter', '?')}章 제목 카드에서 곡이 바뀝니다")
            for kind, lab in (("a", "반전 전"), ("b", "반전 후")):
                it = bgm.get(kind) or {}
                loc = _src(api_keys, it, R.pf(state, "music", f"bgm_{kind}.mp3")) if (it.get("local") or it.get("r2_key")) else ""
                if loc:
                    st.audio(loc)
                    st.caption(f"{lab} · {it.get('seconds', 0)}초 · {it.get('prompt', '')[:160]}")
                elif it.get("error"):
                    st.warning(f"{lab} 곡을 만들지 못했습니다 (이 곡 없이 합성): {it['error']}")

    fin = state.get("final") or {}
    if state.get("gpt_no_credit") or "no credits" in (state.get("gpt_image_error") or ""):
        st.error("OpenAI 잔액이 없어 GPT 그림을 못 그렸습니다. 장면 그림은 flux(주인공이 젊게 나옴)로 대신 그렸습니다. "
                 "platform.openai.com → Settings → Billing 에서 충전한 뒤 새로 만들어 주세요.")
    elif state.get("flux_used") or state.get("gpt_image_fail_count"):
        st.warning(f"GPT 그림이 {state.get('gpt_image_fail_count') or 0}번 실패해 장면 그림 {state.get('flux_used') or 0}장을 "
                   f"예비 모델(flux)로 그렸습니다. flux 는 주인공을 젊게 그리는 경향이 있습니다. "
                   f"실패 이유: {(state.get('gpt_image_error') or '')[:200]} — 'insufficient/quota/billing'이면 OpenAI 결제 잔액을 확인해 주세요.")
    if fin.get("seconds"):
        with st.container(border=True):
            st.markdown(f"**본편 (16:9)** · {hz.fmt_time(fin['seconds'], True)} · {fin.get('bytes', 0) / 1e6:.0f}MB · {fin.get('made_at', '')}")
            _dl(st, api_keys, fin, "⬇ 본편 내려받기", "rd_fin", "video/mp4", out_name(state, "main", "mp4"))
            sub = state.get("subtitles") or {}
            if hz.usable(sub.get("local", "")) or sub.get("r2_key"):
                _dl(st, api_keys, sub, f"⬇ 일본어 자막 파일 (.srt · {sub.get('cues', 0)}줄)", "rd_srt", "application/x-subrip",
                    out_name(state, "subtitles-ja", "srt"))
                st.caption("YouTube 스튜디오(PC) → 동영상 → 자막 → 일본어 → '파일 업로드' → '타이밍 포함'으로 올립니다. "
                           "영상에 굽지 않은 자막이라 시청자가 CC 버튼으로 켜고 끌 수 있습니다.")
            elif sub.get("error"):
                st.caption(f"자막 파일을 만들지 못했습니다: {sub['error'][:150]}")
            thumbs = state.get("thumbnails") or ([state["thumbnail"]] if (state.get("thumbnail") or {}).get("local") else [])

            def _thumb(t, wide=True):
                tl = _src(api_keys, t, t.get("local") or R.pf(state, f"thumbnail_{t.get('tag', 'A')}.jpg")) \
                    if (t.get("local") or t.get("r2_key")) else ""
                if tl:
                    st.image(tl, caption=f"{t.get('tag', '')} · {t.get('label', '')}", use_container_width=wide)
                    _dl(st, api_keys, t, f"⬇ 섬네일 {t.get('tag', '')}", f"rd_th{t.get('tag', '')}", "image/jpeg",
                        out_name(state, "thumbnail" if t.get("tag", "A") == "A" else f"thumbnail-{t.get('tag')}", "jpg"))
                elif t.get("error"):
                    st.caption(f"{t.get('tag', '')} 실패: {t['error'][:100]}")
                else:
                    st.caption(f"섬네일 {t.get('tag', '')} 파일을 불러오지 못했습니다 (서버 재시작으로 지워졌고 클라우드에도 없음) "
                               "— '🔁 제목·설명·섬네일만 새 형식으로 다시 만들기'로 다시 만들 수 있습니다.")
            if state.get("thumb_v2_error") and not any(t.get("tag") == "A" for t in thumbs):
                st.warning(f"기본 섬네일 A(대사 + 얼굴)를 만들지 못해 예비 섬네일만 있습니다: {state['thumb_v2_error'][:150]} "
                           "— 아래 '🔁 제목·설명·섬네일만 새 형식으로 다시 만들기'로 A를 다시 만들 수 있습니다.")
            if thumbs:
                _thumb(thumbs[0])
                if len(thumbs) > 1:
                    with st.expander("예비 섬네일 B·C (조회가 낮을 때 바꿔 끼우기 · 채널 고급 기능이 켜지면 '테스트 및 비교'에 함께)"):
                        cols = st.columns(len(thumbs) - 1)
                        for col, t in zip(cols, thumbs[1:]):
                            with col:
                                _thumb(t)

    shorts = [state.get("trailer") or {}] + list(state.get("trailers") or [])
    for k, it in enumerate(shorts):
        if not (it.get("local") or it.get("r2_key") or it.get("error")):
            continue
        folder = "trailer" if k == 0 else f"trailer{k + 1}"
        suf = "" if k == 0 else f"{k + 1}"
        with st.container(border=True):
            st.markdown(f"**예고 쇼츠 {k + 1} (9:16)**" + (f" · 올릴 날: {it['post_day']}" if it.get("post_day") else ""))
            if it.get("error"):
                st.warning(f"예고 쇼츠 {k + 1} 을(를) 만들지 못했습니다: {it['error']}")
                continue
            loc = _src(api_keys, it, R.pf(state, folder, "trailer.mp4"))
            if loc:
                st.video(loc)
            st.caption(f"{it.get('seconds', 0)}초 · 第{it.get('chapter', '')}章에서")
            if (state.get("final") or {}).get("seconds") and not running:
                if st.button(f"🔁 예고 쇼츠 {k + 1} 다시 만들기 (새 규칙으로 · 이 쇼츠만)", key=f"rd_redo_short{k}",
                             use_container_width=True):
                    keep_day = it.get("post_day")
                    it.clear()                              # 이 자리를 비우면 '쇼츠 하나 더'가 이 자리를 다시 채운다
                    if keep_day:
                        it["post_day"] = keep_day
                    import shutil
                    shutil.rmtree(os.path.dirname(R.pf(state, folder, "x")), ignore_errors=True)
                    manager.save_state(state)
                    R.start_extra_short(state, api_keys, manager.save_state)
                    st.rerun()
            _dl(st, api_keys, it, f"⬇ 예고 쇼츠 {k + 1} 내려받기", f"rd_tr{k}", "video/mp4", out_name(state, f"trailer{suf}", "mp4"))
            cv = it.get("cover") or {}
            cvl = _src(api_keys, cv, R.pf(state, folder, "cover_1080x1920.jpg")) if (cv.get("local") or cv.get("r2_key")) else ""
            if cvl:
                c1, c2 = st.columns([1, 2])
                c1.image(cvl, caption="쇼츠 표지 1080×1920")
                with c2:
                    _dl(st, api_keys, cv, "⬇ 쇼츠 표지 내려받기", f"rd_cv{k}", "image/jpeg", out_name(state, f"trailer{suf}-cover", "jpg"))
                    st.caption("YouTube 스튜디오(PC) → 콘텐츠 → Shorts → 연필 아이콘 → 미리보기 이미지")
            elif cv.get("error"):
                st.caption(f"쇼츠 표지를 만들지 못했습니다: {cv['error'][:150]}")
            st.warning("올린 뒤 꼭: YouTube 스튜디오 → 콘텐츠 → Shorts → 이 쇼츠 → **관련 동영상**에 이 편 본편 선택. "
                       "안 걸면 쇼츠를 끝까지 본 사람이 본편으로 못 넘어옵니다 (금붕어 편: 쇼츠 1.3천 회 → 본편 5회).")
            for lab, key in (("쇼츠 제목", "shorts_title"), ("쇼츠 설명", "description"), ("쇼츠 고정 댓글", "comment")):
                if it.get(key):
                    st.markdown(lab)
                    st.code(it[key], language=None)

    n_have = sum(1 for it in shorts if it.get("local") or it.get("r2_key"))
    if (state.get("final") or {}).get("seconds") and not running and n_have < R.N_SHORTS:
        if st.button(f"🎬 이 편으로 쇼츠 하나 더 (다른 장면 · 지금 {n_have}개)", use_container_width=True, key="rd_more_short"):
            R.start_extra_short(state, api_keys, manager.save_state)
            st.rerun()
        st.caption("새 본편 없이 쇼츠만 올리는 날에 씁니다. 쇼츠 고정 댓글이 이 편 본편으로 안내합니다.")

    pack = state.get("upload_pack")
    if pack and (state.get("final") or {}).get("seconds"):
        try:
            _au = R.self_audit(state)
            _bad = [m for lv, m in _au if lv == "bad"]
            with st.expander(f"🔎 자동 점검 — 확인 필요 {len(_bad)}건 / 통과 {len(_au) - len(_bad)}건", expanded=bool(_bad)):
                for lv, m in _au:
                    st.markdown(("🔴 " if lv == "bad" else "🟢 ") + m)
                st.caption("글과 기록만 점검합니다. 그림과 소리는 직접 확인이 필요합니다.")
        except Exception as e:
            st.caption(f"자동 점검 실패: {e}")
    if pack and pack.get("fact_warn"):
        st.warning("제목·설명문에 원고와 맞지 않는 곳이 남아 있을 수 있습니다. 올리기 전에 확인해 주세요: " + " / ".join(pack["fact_warn"]))
    elif pack and pack.get("fact_fixed"):
        st.caption("제목·설명문을 원고와 대조해 고친 곳: " + " / ".join(pack["fact_fixed"]))
    if (state.get("final") or {}).get("seconds") and not running:
        if st.button("🔁 제목·설명·섬네일만 새 형식으로 다시 만들기", use_container_width=True, key="rd_repack"):
            R.start_repack(state, api_keys, manager.save_state)
            st.rerun()
        st.caption("본편 영상은 그대로 두고 업로드 정보와 섬네일만 바꿉니다. 이미 올린 편은 YouTube 스튜디오에서 제목·섬네일을 교체하세요.")
    if pack:
        with st.container(border=True):
            st.markdown("**업로드 정보 (일본어)**")
            st.markdown("제목")
            st.code(pack.get("title", ""), language=None)
            st.markdown("설명")
            st.code(pack.get("full_description", ""), language=None)
            st.markdown("태그")
            st.code(", ".join(pack.get("tags", [])), language=None)
            st.markdown("재생목록")
            st.code(pack.get("playlist") or R.playlist_for(state.get("plan") or {}), language=None)
            if pack.get("pinned_comment"):
                st.markdown("본편 고정 댓글")
                st.code(pack["pinned_comment"], language=None)
            for k, v in R.UPLOAD_SETTINGS:
                st.caption(f"{k} · {v}")
    if pack and (state.get("final") or {}).get("seconds"):
        from src import youtube_page
        youtube_page.render_upload_box(st, manager, api_keys, state, youtube_page.rodoku_items(state),
                                       pack.get("playlist") or R.playlist_for(state.get("plan") or {}))
